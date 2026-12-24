import std;
import dictionary;

// PoE 1 Lua uses double quotes, and does not indent sequences of scalars.
fn first_quote(text: u8[:], br: bool = false, key: bool = false) -> u8[>..] {
    var out = str("\"");
    for c in text {
        if c == '\r' { if key { out.append("\\r"); } continue; }
        if c == '\n' { out.append(if br { "<br>" } else { "\\n" }); continue; }
        if c == '"' || c == '\\' { out.push('\\'); }
        out.push(c);
    }
    out.push('"'); return out;
}
fn first_key(id: u8[:]) -> u8[>..] {
    let name = lua_key(id); if !starts_with(name, "[") { return name; }
    return str("[", first_quote(id, false, true), "]");
}
fn keyed_start(data: u8[>..]&, key: u8[:]) { format(data, "\t", first_key(key), " = \t{\n"); }
fn keyed_end(data: u8[>..]&) { data.append("\t}, \n"); }
fn keyed_field(data: u8[>..]&, key: u8[:], raw: u8[:]) { format(data, "\t\t", key, " = ", raw, ", \n"); }
fn legacy_members(out: u8[>..]&, pack: game::Table&, i: i64, entries: game::Reader&, monsters: game::Table&, areas: game::Table&) {
    let a = list_at(pack, i, "WorldAreasKeys"); let weights = list_at(pack, i, "Data0");
    if a.count != weights.count && !(a.count > 1 && weights.count == 1) { fail(str("Mismatched area weights for pack ", i)); }
    var places = str("{");
    for j in a.count {
        if j > 0 { places.append(",\n"); }
        let k = a.integer(j);
        format(places, "\t\t\t{\n\t\t\t\tarea_id = ", first_quote(text_at(areas, k, "Id")),
            ", \n\t\t\t\tname = ", first_quote(text_at(areas, k, "Name")), ", \n\t\t\t\tweight = ", weights.integer(if weights.count == 1 { 0 } else { j }), ", \n\t\t\t}");
    }
    places.push('}'); keyed_field(out, "areas", places);
    let links = entries.lookup(i); let bosses = list_at(pack, i, "BossMonster_MonsterVarietiesKeys");
    for group in 2 {
        var list = str("{");
        for j in (if group == 0 { links.count } else { bosses.count }) {
            let k = if group == 0 { reference(entries.table, links.at(j).index, "MonsterVarietiesKey") } else { bosses.integer(j) };
            if group == 0 && k < 0 { continue; }
            if list.len > 1 { list.append(",\n"); }
            format(list, "\t\t\t{\n\t\t\t\tmonster_id = ", first_quote(text_at(monsters, k, "Id")),
                ", \n\t\t\t\tname = ", first_quote(text_at(monsters, k, "Name")), ", \n\t\t\t}");
        }
        list.push('}'); keyed_field(out, if group == 0 { "monsters" } else { "boss_monsters" }, list);
    }
}

// Convert <Colour>{line} in the two Necropolis text fields. Unknown or
// malformed fragments are literal source text, not markup to strip.
fn pack_markup(text: u8[:]) -> u8[>..] {
    var value = str(""); var i = 0;
    while i < text.len {
        if text[i] == '<' {
            let at = position(text[i + 1..], '>');
            if at > 0 && i + at + 2 < text.len && text[i + at + 2] == '{' {
                let from = i + at + 3; let stop = position(text[from..], '}');
                if stop > 0 {
                    let tag = folded(text[i + 1..i + 1 + at]); let lines = split(text[from..from + stop], '\n');
                    for line, j in lines {
                        if j + 1 == lines.len && line.len == 0 { break; }
                        if j > 0 { value.push('\n'); }
                        format(value, "{{c|", tag, "|", line, "}}");
                    }
                    i = from + stop + 1; continue;
                }
            }
        }
        value.push(text[i]); i++;
    }
    return value;
}
fn pack_desc(text: u8[:], leader: bool, cats: game::Table&, tags: game::Table&) -> u8[>..] {
    let markup = pack_markup(text); let lines = split(markup, '\n'); var result = str("");
    for raw, i in lines {
        if i + 1 == lines.len && raw.len == 0 { break; } // splitlines discards final delimiter
        let line = if ends_with(raw, "\r") { raw[..raw.len - 1] } else { raw };
        if i == 0 && !leader {
            var decorated = str(line);
            for k in cats.count {
                if find(decorated, text_at(cats, k, "Name")) >= 0 {
                    let next = str("{{moncat|", text_at(tags, reference(cats, k, "Tag"), "Id"), "}}", decorated);
                    decorated = copy(next);
                }
            }
            result.append(decorated); continue;
        }
        if i > 0 {
            result.push('\n');
            if !leader { result.append("* "); }
            else if line.len > 0 && find(line, "Pack Leader") < 0 { result.append(if starts_with(line, "{{c|white|") { "* " } else { "** " }); }
        }
        result.append(line);
    }
    return result;
}
fn legacy_packs(t: game::Table[:], out: Drafts&) {
    let packs = t[0]; let necro = t[4]; let embers = t[8];
    var entries = game::Reader {}; entries.load(t[1]);
    let col = entries.physical("MonsterPacksKey"); if col < 0 { fail("Missing MonsterPacksKey."); }
    entries.build_index(col, true);
    var body = str("local data = {\n"); var keys: u8[>..] = []; var seen = dictionary<const u8[:], bool> {};
    for i in packs.count {
        let key = retain(keys, text_at(packs, i, "Id"));
        if trim(key).len == 0 || !seen.insert(key, true) { fail(str("Empty or duplicate pack ID: ", key)); }
        keyed_start(body, key); keyed_field(body, "id", first_quote(key));
        let labels = ["min_count", "max_count", "additional_count", "boss_count", "boss_chance"];
        for k, j in ["Unknown1", "Unknown2", "Unknown0", "BossMonsterCount", "BossMonsterSpawnChance"] {
            keyed_field(body, labels[j], str(integer_at(packs, i, k)));
        }
        legacy_members(body, packs, i, entries, t[2], t[3]); keyed_end(body);
    }
    body.append("}\nreturn data"); module_page(out, true, "monster_packs", "Monster_packs/data", body);
    var by_pack = game::Reader {}; by_pack.load(packs); let foreign = by_pack.physical("NecropolisPack");
    if foreign < 0 { fail("Missing NecropolisPack."); } by_pack.build_index(foreign, true);
    var data = str("local data = {\n");
    for i in necro.count {
        let key = text_at(necro, i, "Id"); keyed_start(data, key); keyed_field(data, "id", first_quote(key));
        keyed_field(data, "name", first_quote(text_at(necro, i, "Name")));
        keyed_field(data, "description", first_quote(pack_desc(text_at(necro, i, "Description"), false, t[5], t[6])));
        let leader = text_at(necro, i, "PackLeader2"); if leader.len > 0 {
            let desc = pack_desc(leader, true, t[5], t[6]); if desc.len > 0 { keyed_field(data, "leader", first_quote(desc)); }
        }
        let mod = reference(necro, i, "Mod"); if mod >= 0 { keyed_field(data, "mod_id", first_quote(text_at(t[7], mod, "Id"))); }
        let related = by_pack.lookup(i);
        if related.count > 0 {
            var ids = str("{");
            for j in related.count { if j > 0 { ids.append(",\n"); } ids.append(first_quote(text_at(packs, related.at(j).index, "Id"))); }
            ids.push('}'); keyed_field(data, "monster_pack_ids", ids);
        }
        keyed_end(data);
    }
    data.append("}\nreturn data"); module_page(out, true, "necropolis_packs", "Necropolis_packs/data", data);
    var lookup = str("local data = {\n");
    for i in embers.count {
        let item = reference(embers, i, "Item"); keyed_start(lookup, text_at(t[9], item, "Name"));
        keyed_field(lookup, "item_id", first_quote(text_at(t[9], item, "Id")));
        keyed_field(lookup, "pack_id", first_quote(text_at(necro, reference(embers, i, "Pack"), "Id"))); keyed_end(lookup);
    }
    lookup.append("}\nreturn data"); module_page(out, true, "necropolis_pack_lookup", "Necropolis_pack_lookup/data", lookup);
}
