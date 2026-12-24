import std;
import dictionary;

struct StatSlot { index: i64, link: game::Column, low: game::Column, high: game::Column }
struct Inactive { index: i64, low: i64, high: i64 }

fn stat_slots(t: game::Table&, first: bool) -> StatSlot[>..] {
    var slots: StatSlot[>..] = [];
    for i in 1..9 {
        let link = t.column(str(if first { "StatsKey" } else { "Stat" }, i));
        if link.size > 0 { slots.push(StatSlot { i, link, t.column(str("Stat", i, "Min")), t.column(str("Stat", i, "Max")) }); }
    }
    return slots;
}

fn stat_public(stats: game::Table&, n: i64) -> bool {
    let col = stats.column("IsPublic");
    if col.size == 0 { return true; }
    let x = stats.cells(n, col);
    if x.count == 0 { return true; }
    return x.integer(0) != 0;
}

fn cell_int(t: game::Table&, row: i64, col: game::Column, fallback: i64) -> i64 {
    if col.size == 0 { return fallback; }
    let x = t.cells(row, col);
    if x.count == 0 || x.missing(0) || x.kind == game::Kind.Float || x.kind == game::Kind.Flag || x.kind == game::Kind.Invalid { return fallback; }
    return x.integer(0);
}

fn cell_range(t: game::Table&, row: i64, col: game::Column) -> i64 {
    if col.size == 0 { return 0; }
    let x = t.cells(row, col);
    if x.count == 0 || x.missing(0) { return 0; }
    return x.integer(0);
}

fn count_buffs(mods: game::Table&, row: i64, templates: game::Table&, first: bool) -> i64 {
    var count = 0;
    let main = reference(mods, row, if first { "BuffTemplate1" } else { "BuffTemplate" });
    if main >= 0 && main < templates.count { count++; }
    let other, ok = mods.list(row, mods.column("BuffTemplate2"));
    if ok {
        for j in other.count { let n = other.integer(j); if n >= 0 && n < templates.count { count++; } }
    }
    return count;
}

fn stat_fields(b: Infobox&, stat: game::Stat, index: i64) {
    b.put(str("stat", index, "_id"), stat.id);
    b.put(str("stat", index, "_min"), stat.low);
    b.put(str("stat", index, "_max"), stat.high);
}

fn inverted(stat: game::Stat) -> game::Stat {
    let id = stat.id;
    if id == "base_mana_cost_+_with_non_channelling_skills" || id == "base_mana_cost_+_with_channelling_skills" {
        return game::Stat { id, abs(stat.low), abs(stat.high) };
    }
    if (any(["base_maximum_life", "base_maximum_mana", "base_maximum_energy_shield", "base_cold_damage_resistance_%", "base_fire_damage_resistance_%", "base_lightning_damage_resistance_%", "base_minimum_endurance_charges", "base_minimum_frenzy_charges", "base_minimum_power_charges"]) { it == id }) {
        return game::Stat { id, -abs(stat.low), -abs(stat.high) };
    }
    return stat;
}

fn mod_title(name: u8[:]) -> u8[>..] {
    var text = str(name);
    var initial = true;
    for c, i in text {
        if c == '_' { text[i] = ' '; initial = true; continue; }
        if initial && c >= 'a' && c <= 'z' { text[i] -= 32; }
        initial = false;
    }
    return text;
}

fn mod_name(links: game::Links&, name: u8[:]) -> u8[>..] {
    if starts_with(name, "<") {
        let line, rest, more = split_once(name, '\n');
        let title = clean_runes(trim(line));
        let rgb, text, found = split_once(title, ")>{");
        if starts_with(rgb, "<rgb(") && found && ends_with(text, "}") && text.len > 1 {
            return links.keywords(text[..text.len - 1], false, true);
        }
    }
    return str(name);
}

fn linked_ids(table: game::Table&, refs: game::Cells, field: u8[:] = "Id") -> u8[>..] {
    var out: u8[>..] = [];
    let col = table.column(field);
    for j in refs.count {
        if !refs.missing(j) { comma(out, field_text(table, refs.integer(j), col)); }
    }
    return out;
}

fn weights(b: Infobox&, tags: game::Table&, kind: u8[:], refs: game::Cells, values: game::Cells) {
    let col = tags.column("Id");
    for i in min(refs.count, values.count) {
        b.put(str(kind, "_weight", i + 1, "_tag"), field_text(tags, refs.integer(i), col));
        b.put(str(kind, "_weight", i + 1, "_value"), values.integer(i));
    }
}

fn sell_prices(price: game::Table&, base: game::Table&, index: game::RowIndex&, data: u8[>..]&) -> const u8[:][>..] {
    var prices: const u8[:][>..] = [];
    let rules = split(embed_file("game/data/mod_prices.tsv"), '\n');
    for i in price.count {
        let id = text_at(price, i, "Id");
        var fields: u8[>..] = [];
        for row in rules {
            let code, items, found = split_once(row, '\t');
            if !found || code != id { continue; }
            if index.count() == 0 && !index.build(base, base.column("Id")) { fail("Invalid currency index."); }
            for item in split(items, '\t') {
                let key, value, ok = split_once(item, ' ');
                let n = index.lookup(key);
                if n < 0 { continue; }
                if fields.len > 0 { fields.push('\t'); }
                format(fields, text_at(base, n, "Name"), "\t", value);
            }
            break;
        }
        prices.push(retain(data, fields));
    }
    return prices;
}

fn mod_buffs(b: Infobox&, mods: game::Table&, row: i64, templates: game::Table&, definitions: game::Table&, first: bool, excluded: i64[>..]&) -> bool {
    let main = reference(mods, row, if first { "BuffTemplate1" } else { "BuffTemplate" });
    let other = list_at(mods, row, "BuffTemplate2");
    var shown = false;
    var granted = false;
    for i in other.count + 1 {
        let buff = if i == 0 { main } else { other.integer(i - 1) };
        if buff < 0 || buff >= templates.count { continue; }
        let n = reference(templates, buff, if first { "BuffDefinitionsKey" } else { "BuffDefinition" });
        if !shown && n >= 0 && n < definitions.count {
            b.put("granted_buff_id", text_at(definitions, n, "Id"));
            b.put("granted_buff_value", integer_at(templates, buff, "AuraRadius"));
            granted = true;
        }
        shown = true;
        let ids = list_at(templates, buff, if first { "StatsKey" } else { "Stats" });
        for j in ids.count { excluded.push(ids.integer(j)); }
    }
    return granted;
}

struct GrantedSkill { mod: i64, skill: i64, column: const u8[:] }
fn extra_skills(t: game::Table[:]) -> GrantedSkill[>..] {
    var result: GrantedSkill[>..] = [];
    for col, j in ["SkillGem", "Skill"] {
        let source = t[11 + j];
        for i in source.count {
            let mod = reference(source, i, "Mod");
            let gem = reference(source, i, col);
            var skill = -1;
            if gem >= 0 && gem < t[13].count {
                let effects = list_at(t[13], gem, "GemEffects");
                if effects.count == 1 { skill = reference(t[14], effects.integer(0), "GrantedEffect"); }
            }
            result.push(GrantedSkill { mod, skill, col });
        }
    }
    return result;
}

fn mod_skills(b: Infobox&, row: i64, id: u8[:], refs: game::Cells, levels: game::Table&, effects: game::Table&, extra: GrantedSkill[:], first: bool) -> bool {
    var list: i64[>..] = [];
    for j in refs.count {
        let n = reference(levels, refs.integer(j), "GrantedEffect");
        if first || !contains(list, n) { list.push(n); }
    }
    for link in extra {
        if link.mod != row { continue; }
        if link.skill < 0 { fail(str(id, ": expected one effect for ", link.column)); }
        if !contains(list, link.skill) { list.push(link.skill); }
    }
    var labels: u8[>..] = [];
    for n in list { comma(labels, text_at(effects, n, "Id")); }
    if labels.len > 0 { b.put("granted_skill", labels); }
    return labels.len > 0;
}

fn display_grant(ctx: StatContext&, stats: game::Stat[:], refs: game::Cells, levels: game::Table&, effects: game::Table&) -> u8[>..] {
    if refs.count == 0 || !(any(stats) { it.low == 0 && it.high == 0 && starts_with(it.id, "local_display_") }) { return str(""); }
    let n = refs.integer(0);
    let effect = reference(levels, n, "GrantedEffect");
    let support = integer_at(effects, effect, "IsSupport") == 1;
    let key = if support { "ModGrantsSupportEffectWithLevel" } else if integer_at(effects, effect, "CannotBeSupported") == 1 { "ModGrantsEffect" } else { "ModGrantsEffectWithLevel" };
    var link = str("{{sl|id=", text_at(effects, effect, "Id"));
    if support {
        let name = text_at(effects, effect, "SupportName");
        if name.len > 0 { format(link, "|name=", name); }
    }
    link.append("}}");
    var line: u8[>..] = []; var result: u8[>..] = [];
    format_replaced(line, ctx.client_text(key), "{0}", link);
    format_replaced(result, line, "{1}", str(integer_at(levels, n, "Level")));
    return result;
}

fn mod_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, stream: bool = false, job: BatchPages? = null) {
    let first = r.game_id == 1;
    let domains = game::mod_domains(first, build);
    let common = ["Mods", "Stats", "ModType", "ModFamily", "Tags", "GrantedEffectsPerLevel", "GrantedEffects", "BuffTemplates", "BuffDefinitions", "ClientStrings", "KeywordPopups"];
    var tables: const u8[:][>..] = [];
    tables.append(common);
    if first { tables.append(["ModSellPriceTypes", "BaseItemTypes"]); }
    else { tables.append(["CharacterSkillDisplayMods", "ModGrantedSkills", "SkillGems", "GemEffects"]); }
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var t: game::Table[>..] = [];
    wiki_tables(root, build, lang, r.game_id, tables[..], 1, data, fields, t);
    let mods = t[0]; let stats = t[1]; let types = t[2]; let families = t[3]; let tags = t[4];
    let levels = t[5]; let effects = t[6];
    let selected = select_rows(mods, r, rows, build);
    if selected.len == 0 { fail("No modifiers found."); }
    let slots = stat_slots(mods, first);
    let domain_col = mods.column("Domain"); let gen_col = mods.column("GenerationType");
    let id_col = mods.column("Id"); let name_col = mods.column("Name");
    let type_col = mods.column(if first { "ModTypeKey" } else { "ModType" });
    let tag_col = if first { "ImplicitTagsKeys" } else { "ImplicitTags" };
    let grant_col = if first { "GrantedEffectsPerLevelKeys" } else { "GrantedEffectsPerLevel" };
    let spawn_col = if first { "SpawnWeight_TagsKeys" } else { "SpawnWeight_Tags" };
    var links = game::Links {};
    if !first || lang == "English" { links.init_links(first); }
    if !first {
        if lang == "English" { links.keyword_terms(t[10]); }
        else {
            wiki_tables(root, build, "English", 2, ["KeywordPopups"], 0, data, fields, t);
            links.keyword_terms(t[t.len - 1]);
        }
    }
    var book = game::Descriptions {};
    var clients = game::RowIndex {};
    var extra:  GrantedSkill[>..] = [];
    var prices: const u8[:][>..]  = [];
    var currency = game::RowIndex {};
    if first { prices.append(sell_prices(t[11], t[12], currency, data)); }
    else { extra.append(extra_skills(t[..])); }
    var paths: const u8[:][>..] = [];
    var wanted = dictionary<const u8[:], i64> {};
    fn need(name: const u8[:]) {
        if wanted.contains(name) { return; }
        wanted.insert(name, paths.len);
        paths.push(retain(data, csd_path(first, name)));
    }
    for i in selected {
        let domain = linked(mods, i, domain_col);
        if domain < 1 || domain > domains.len || domains[domain - 1] == "-" { fail(str("Unknown modifier domain: ", domain)); }
        let kind = domains[domain - 1];
        need(game::mod_csd(first, kind, linked(mods, i, gen_col)));
        if kind == "monster" { need("stat_descriptions.csd"); }
        if !first && kind == "area" && build.len > 0 { need("endgame_map_stat_descriptions.csd"); }
        if kind == "desecrated" { need("map_stat_descriptions.csd"); }
        if !first && kind == "heist_area" { need("heist_equipment_stat_descriptions.csd"); }
    }
    var index = storage::Index {};
    var lookups = Quantifiers { root, build, lang, r.game_id, index };
    for key, i in tables { lookups.tables.insert(key, t[i]); }
    lookups.register(paths);
    if !storage::index_data(root, paths[..], index) { fail("Cannot read description index."); }
    let ctx = StatContext { first, book, links, t[9], clients, lookups };
    custom_descriptions(book, first, lang);
    fn source(name: u8[:]) -> i64 {
        let slot = wanted.get(name);
        guard slot else { fail(str("Missing description file ", name)); return -1; }
        return load_csd(book, root, paths[slot], lang, index);
    }
    for row in selected {
        let id = field_text(mods, row, id_col);
        let domain = linked(mods, row, domain_col);
        let kind = domains[domain - 1];
        let generation = linked(mods, row, gen_col);
        let level = cell_int(mods, row, mods.column("Level"), 0);
        let name, name_ok = mods.text(row, name_col);
        if !name_ok { name.clear(); }
        let type_key = linked(mods, row, type_col);
        let type_name = if type_key >= 0 && type_key < types.count { text_at(types, type_key, "Name") } else { str("") };
        let groups = linked_ids(families, list_at(mods, row, "Families"));
        var hold: u8[>..] = [];
        if count_buffs(mods, row, t[7], first) > 1 {
            add_issue(hold, "Multiple granted buffs cannot share one wiki field");
        }
        var names:            u8[>..]          = [];
        var rolls:            game::Stat[>..]  = [];
        var linked_ids_order: i64[>..]         = [];
        var public_ids:       const u8[:][>..] = [];
        var inactive:         Inactive[>..]    = [];
        var last_link = 0;
        for slot in slots {
            let n = linked(mods, row, slot.link);
            if n == -1 {
                if !first {
                    let low = cell_range(mods, row, slot.low);
                    let high = cell_range(mods, row, slot.high);
                    if low != 0 || high != 0 { inactive.push(Inactive { slot.index, low, high }); }
                }
                continue;
            }
            if n < 0 || n >= stats.count { fail(str(id, ": ", slot.link.name, " refers to unavailable Stats row ", n, ".")); }
            let low = mods.cells(row, slot.low);
            let high = mods.cells(row, slot.high);
            let key = retain(names, text_at(stats, n, "Id"));
            if low.missing(0) || high.missing(0) { fail(str(id, ": missing stat range for ", key)); }
            let stat = game::Stat { key, low.integer(0), high.integer(0) };
            rolls.push(stat); linked_ids_order.push(n);
            last_link = slot.index;
            if !first && stat_public(stats, n) && !contains_id(public_ids[..], key) { public_ids.push(key); }
        }
        var complete = false;
        if !first && type_key >= 0 && type_key < types.count {
            let stat_col = types.column("Stat");
            if stat_col.size > 0 {
                let declared, ok = types.list(type_key, stat_col);
                let count = if ok { declared.count } else { 0 };
                complete = count == rolls.len;
                if complete && ok {
                    for j in count {
                        if declared.missing(j) { complete = false; break; }
                        let n = declared.integer(j);
                        let key = if n >= 0 && n < stats.count { text_at(stats, n, "Id") } else { str("") };
                        if key != rolls[j].id { complete = false; break; }
                    }
                }
                if !complete { add_issue(hold, "Linked stats disagree with ModType"); }
            }
        }
        if !first && inactive.len > 0 {
            let valid_storage = complete && inactive[0].index > last_link;
            if !valid_storage {
                for item in inactive {
                    add_issue(hold, str("Stat", item.index, " has a nonzero range but no stat ID (", item.low, ", ", item.high, ")"));
                }
                inactive.clear();
            }
        }
        var b = box("Mod", 32, lua, !first);
        b.put("id", id);
        if !first && groups.len > 0 { b.put("mod_groups", groups); }
        b.put("domain", domain);
        b.put("generation_type", generation);
        if !first || level > 0 { b.put("required_level", level); }
        let max_col = mods.column("MaxLevel");
        let max_level = cell_int(mods, row, max_col, level);
        if !first && max_col.size > 0 && max_level != 100 { b.put("max_level", max_level); }
        if name.len > 0 && !(complete && name == "TBD") {
            if first { b.put("name", name); } else { b.put("name", mod_name(links, name)); }
        }
        if first && groups.len > 0 { b.put("mod_groups", groups); }
        if type_name.len > 0 { b.put("mod_type", type_name); }
        let labels = linked_ids(tags, list_at(mods, row, tag_col));
        if labels.len > 0 { b.put("tags", labels); }
        if first { b.put("game_mode", integer_at(mods, row, "GameMode")); }
        else if domain >= 29 && domains.len == 40 { b.put("domain_name", mod_title(kind)); }
        var excluded: i64[>..] = [];
        let has_buff = mod_buffs(b, mods, row, t[7], t[8], first, excluded);
        let grants = list_at(mods, row, grant_col);
        let has_skill = mod_skills(b, row, id, grants, levels, effects, extra, first);
        var values:    game::Stat[>..]  = [];
        var conflicts: const u8[:][>..] = [];
        // PoE 1 publishes every retained slot, even when equal rolls share a description.
        var retained: i64[>..] = [];
        for stat, k in rolls {
            let n = linked_ids_order[k];
            if !first { b.stat_fields(stat, k + 1); }
            if contains(excluded, n) || (first && stat.low == 0 && stat.high == 0 && !starts_with(stat.id, "local_display_")) { continue; }
            if first { retained.push(k); }
            if contains_id(conflicts[..], stat.id) { continue; }
            var existing = -1;
            for old, j in values { if old.id == stat.id { existing = j; break; } }
            if existing >= 0 {
                if values[existing].low != stat.low || values[existing].high != stat.high {
                    if first { fail(str("Conflicting amounts for ", stat.id, " in ", id)); }
                    var j = existing;
                    while j + 1 < values.len { values[j] = values[j + 1]; j++; }
                    values.pop();
                    conflicts.push(stat.id);
                }
                continue;
            }
            values.push(stat);
        }
        if !first {
            var sorted_conflicts: const u8[:][>..] = [];
            sorted_conflicts.append(conflicts);
            sort(sorted_conflicts) { a, b => compare(a, b) < 0 };
            for c in sorted_conflicts {
                if !complete || c != "dummy_stat_display_nothing" || contains_id(public_ids[..], c) {
                    add_issue(hold, str("Conflicting ranges for ", c, "; translation omitted"));
                }
            }
        }
        var inputs: game::Stat[>..] = [];
        let reverse = find(id, "Inverted") >= 0;
        for stat in values { inputs.push(if reverse { inverted(stat) } else { stat }); }
        var private: const u8[:][>..] = [];
        if !first {
            for stat in values {
                if !contains_id(public_ids[..], stat.id) { private.push(stat.id); }
            }
        }
        let spawn = list_at(mods, row, spawn_col);
        var file = source(game::mod_csd(first, kind, generation));
        if kind == "desecrated" {
            for j in spawn.count { if text_at(tags, spawn.integer(j), "Id") == "map" { file = source("map_stat_descriptions.csd"); break; } }
        }
        if !first && kind == "area" && build.len > 0 {
            for stat in inputs {
                var known: i64[>..] = [];
                book.lookup_groups(file, stat.id, false, known);
                if known.len > 0 { continue; }
                let other = source("endgame_map_stat_descriptions.csd");
                book.lookup_groups(other, stat.id, false, known);
                if known.len > 0 { file = other; break; }
            }
        }
        let fallback = if kind == "monster" { source("stat_descriptions.csd") } else { -1 };
        var description: u8[>..] = [];
        if first { description.append(display_grant(ctx, inputs, grants, levels, effects)); }
        if !first && kind == "heist_area" {
            var normal: game::Stat[>..] = []; var contract: game::Stat[>..] = [];
            let heist = source("heist_equipment_stat_descriptions.csd");
            for stat in inputs {
                if stat.id == "heist_contract_alert_level_+%_final" || stat.id == "heist_contract_lockdown_timer_+%" {
                    var found: i64[>..] = [];
                    if !book.lookup_groups(file, stat.id, false, found) && found.len == 0 {
                        book.lookup_groups(heist, stat.id, false, found);
                        if found.len > 0 { contract.push(stat); continue; }
                    }
                }
                normal.push(stat);
            }
            append_stat(description, ctx.stats_text(file, normal, complete, hold, private[..]));
            append_stat(description, ctx.stats_text(heist, contract, complete, hold, private[..]));
        } else { append_stat(description, ctx.stats_text(file, inputs, complete, hold, private[..], fallback)); }
        b.put("stat_text", description);
        var unused = false;
        if !first {
            unused = find(name, "[DNT-UNUSED]") >= 0 || find(description, "[DNT-UNUSED]") >= 0;
            if (!complete && name == "TBD") || (!unused && (find(name, "[DNT") >= 0 || find(name, "[UNUSED") >= 0 || find(description, "[DNT") >= 0 || find(description, "[UNUSED") >= 0)) {
                add_issue(hold, "Client marks the modifier as unfinished or unused");
            }
            if find(description, "<Monster Mod>") >= 0 { add_issue(hold, "Client description has an unresolved monster modifier"); }
            if level < 0 || max_level < level { add_issue(hold, "Invalid modifier level range"); }
            if !complete && trim(description).len == 0 && (values.len > 0 || conflicts.len > 0 || (!has_skill && !has_buff)) {
                add_issue(hold, "No modifier description for the client effect");
            }
        }
        if first {
            for k, j in retained { b.stat_fields(rolls[k], j + 1); }
            for j in grants.count {
                let key = grants.integer(j);
                b.put(str("granted_effect", j + 1, "_id"), text_at(effects, reference(levels, key, "GrantedEffect"), "Id"));
                b.put(str("granted_effect", j + 1, "_level"), integer_at(levels, key, "Level"));
            }
        }
        b.weights(tags, "spawn", spawn, list_at(mods, row, "SpawnWeight_Values"));
        if first {
            b.weights(tags, "generation", list_at(mods, row, "GenerationWeight_TagsKeys"), list_at(mods, row, "GenerationWeight_Values"));
            if type_key >= 0 && type_name != "SellPriceIsWisdomFragment" {
                let ids = list_at(types, type_key, "ModSellPriceTypesKeys");
                for j in ids.count {
                    let k = ids.integer(j);
                    if k < 0 || k >= prices.len || prices[k].len == 0 { continue; }
                    let fields = split(prices[k], '\t');
                    for slot in fields.len / 2 {
                        b.put(str("sell_price", slot + 1, "_name"), fields[slot * 2]);
                        b.put(str("sell_price", slot + 1, "_amount"), fields[slot * 2 + 1]);
                    }
                }
            }
        }
        if job { b.close_box(); job.add_batch_page("Modifier:", id, b.body, hold, unused); } else if stream {
            b.close_box();
            draft_record(row, id, b.body, hold, unused, complete && name == "TBD", inactive[..]);
        } else { b.finish(out, "mod", id, hold, unused); }
    }
    if job { if job.pages != mods.count { fail("Incomplete modifier export."); } }
}
