import std;
import dictionary;
import json;

struct Rows { first: bool, count: i64, body: u8[>..] }
fn rows(first: bool) -> Rows { return Rows { first, 0, str("local data = {") }; }
fn begin_row(r: Rows&) {
    if r.count > 0 { r.body.append(",\n"); }
    else if !r.first { r.body.push('\n'); }
    r.body.append("\t{\n"); r.count++;
}
fn end_row(r: Rows&) { r.body.append("\t}"); }
fn raw_field(r: Rows&, key: u8[:], value: u8[:]) {
    format(r.body, "\t\t", key, " = ", value, if r.first { ", \n" } else { ",\n" });
}
fn string_field(r: Rows&, key: u8[:], value: u8[:]) {
    if !r.first { raw_field(r, key, lua_quote(value)); return; }
    var s: u8[>..] = []; json::format_string(s, value); raw_field(r, key, s);
}
fn finish_rows(r: Rows&, out: Drafts&, name: u8[:]) {
    if !r.first && r.count > 0 { r.body.push('\n'); }
    r.body.append("}\nreturn data");
    page(out, str(if r.first { "" } else { "lua_module_" }, name, ".lua"), r.body);
}
fn decimal_field(r: Rows&, key: u8[:], value: f64) {
    var b: u8[64] = [0; 64]; let n = decimal(value, b);
    if n == 0 { fail("Invalid module number."); }
    if contains(b[..n], '.') || contains(b[..n], 'e') { raw_field(r, key, b[..n]); }
    else { raw_field(r, key, str(b[..n], ".0")); }
}
fn module_links(text: u8[:], strip: bool) -> u8[>..] {
    var out: u8[>..] = []; var rest: const u8[:] = text;
    while rest.len > 0 {
        let pre, tail, found = split_once(rest, '['); out.append(pre); if !found { break; }
        let token, end, closed = split_once(tail, ']');
        if !closed { out.push('['); out.append(tail); break; }
        let id, label, both = split_once(token, '|');
        if strip { out.append(if both { label } else { id }); }
        else { format(out, "{{keyword|", token, "}}"); }
        rest = end;
    }
    return out;
}
fn module_text(root: u8[:], path: u8[:], index: storage::Index&) -> u8[>..] {
    var raw: u8[>..] = [];
    if !storage::load(root, path, index, raw) { fail(str("Cannot read ", path)); }
    let text, ok = game::stat_text(raw); if !ok { fail(str("Invalid text: ", path)); }
    return text;
}
fn object_stats(root: u8[:], first: bool, lang: u8[:], out: Drafts&) {
    let csd = if first { "Metadata/StatDescriptions/stat_descriptions.csd" } else { "Data/StatDescriptions/stat_descriptions.csd" };
    let paths: const u8[:][] = ["Metadata/Characters/Character.ot", "Metadata/Monsters/Monster.ot", csd];
    var index = storage::Index {}; if !storage::index_data(root, paths[..], index) { fail("Cannot read object index."); }
    let text = module_text(root, csd, index);
    var blocks = dictionary<const u8[:], const u8[:]> {};
    var start = -1; var pos = 0;
    for line in split(text, '\n') {
        if trim(line) == "description" { start = pos; }
        else if start >= 0 && trim(line).len > 0 {
            let keys = words(line);
            if keys.len == 2 && keys[0] == "1" && !blocks.contains(keys[1]) { blocks.insert(keys[1], text[start..]); }
            start = -1;
        }
        pos += line.len + 1;
    }
    for name, i in ["Character", "Monster"] {
        let file = module_text(root, paths[i], index);
        var r = rows(first); var active = false;
        for raw in split(file, '\n') {
            let line = trim(raw);
            if line == "Stats" { active = true; continue; }
            if !active { continue; } if line == "}" { break; }
            let key, rhs, found = split_once(line, '='); if !found { continue; }
            let n, valid = parse_int(trim(rhs)); if !valid || n == 0 { continue; }
            let id = trim(key);
            begin_row(r); string_field(r, "name", name); string_field(r, "id", id); raw_field(r, "value", str(n));
            var label: u8[>..] = [];
            let entry = blocks.get(id);
            if entry { let rendered, ok = game::translate(entry, id, [n], lang); if ok { label.append(module_links(rendered, true)); } }
            string_field(r, "stat_text", label); end_row(r);
        }
        finish_rows(r, out, str(if first { name } else if i == 0 { "character" } else { "monster" }, "_stats"));
    }
}

fn text_at(t: game::Table&, i: i64, key: u8[:]) -> u8[>..] { return field_text(t, i, t.column(key)); }
fn integer_at(t: game::Table&, i: i64, key: u8[:]) -> i64 {
    let x = t.cells(i, t.column(key)); if x.count == 0 { fail(str("Missing field: ", key)); } return x.integer(0);
}
fn reference(t: game::Table&, i: i64, key: u8[:]) -> i64 { return linked(t, i, t.column(key)); }
fn list_at(t: game::Table&, i: i64, key: u8[:]) -> game::Cells {
    let xs, ok = t.list(i, t.column(key)); if !ok { fail(str("Invalid list: ", key)); } return xs;
}
fn bestiary(t: game::Table[:], out: Drafts&) {
    let recipes = t[0]; let parts = t[1];
    var a = rows(true); var b = rows(true); var links = rows(true);
    for i in recipes.count {
        let id = text_at(recipes, i, "Id"); begin_row(a); string_field(a, "id", id);
        string_field(a, "header", text_at(t[2], reference(recipes, i, "Category"), "Text"));
        let desc = text_at(recipes, i, "Description"); let note = text_at(recipes, i, "Notes");
        if desc.len > 0 { string_field(a, "subheader", module_links(desc, false)); }
        if note.len > 0 { string_field(a, "notes", note); }
        raw_field(a, "game_mode", str(integer_at(recipes, i, "GameMode"))); end_row(a);
        let refs = list_at(recipes, i, "BestiaryRecipeComponentKeys");
        var order: i64[>..] = []; var amounts = dictionary<i64, i64> {};
        for k in refs.count {
            let index = refs.integer(k); let count = amounts.get(index);
            if !count { order.push(index); } amounts.update(index, 0) { it += 1; };
        }
        for index in order {
            let amount = amounts.get(index); guard amount else { continue; }
            begin_row(links); string_field(links, "recipe_id", id); string_field(links, "component_id", text_at(parts, index, "Id"));
            raw_field(links, "amount", str(amount)); end_row(links);
        }
    }
    for i in parts.count {
        begin_row(b); string_field(b, "id", text_at(parts, i, "Id")); raw_field(b, "min_level", str(integer_at(parts, i, "MinLevel")));
        let keys = ["family", "beast_group", "genus", "mod_id", "monster", "rarity"];
        for field, j in ["BestiaryFamiliesKey", "BestiaryGroupsKey", "BestiaryGenusKey", "ModsKey", "BestiaryCapturableMonstersKey", "BeastRarity"] {
            let k = reference(parts, i, field); if k < 0 { continue; }
            if j == 4 { string_field(b, keys[j], text_at(t[9], reference(t[7], k, "MonsterVarietiesKey"), "Name")); }
            else { string_field(b, keys[j], text_at(t[3 + j], k, if j == 3 { "Id" } else if j == 5 { "Text" } else { "Name" })); }
        }
        end_row(b);
    }
    finish_rows(a, out, "bestiary_recipes"); finish_rows(b, out, "bestiary_components"); finish_rows(links, out, "bestiary_recipe_components");
}

struct LevelPair { level: i64, left: i64 = -1, right: i64 = -1 }
fn scaling(a: game::Table&, b: game::Table&, first: bool, life: bool, out: Drafts&) {
    let key = if life { "Level" } else { "MapLevel" };
    var levels: LevelPair[>..] = [];
    var seen = dictionary<i64, LevelPair?> {};
    for side in 2 {
        let t = if side == 0 { a } else { b };
        let col = t.column(key);
        for i in t.count {
            let cell = t.cells(i, col); let level = cell.integer(0);
            if !seen.contains(level) { seen.insert(level, levels.push(LevelPair { level, -1, -1 })); }
            let row = seen.get(level); guard row else { continue; }
            if (side == 0 && row.left >= 0) || (side == 1 && row.right >= 0) { fail(str("duplicate ", key, " ", level)); }
            if side == 0 { row.left = i; } else { row.right = i; }
        }
    }
    sort(levels) { x, y => x.level < y.level };
    var r = rows(first);
    for pair in levels {
        begin_row(r); raw_field(r, "level", str(pair.level));
        if life {
            if pair.left >= 0 { raw_field(r, "magic", str(integer_at(a, pair.left, "Life"))); }
            if pair.right >= 0 { raw_field(r, "rare", str(integer_at(b, pair.right, "Life"))); }
        } else {
            if pair.left >= 0 {
                raw_field(r, "life", str(integer_at(a, pair.left, "LifePercentIncrease")));
                raw_field(r, "damage", str(integer_at(a, pair.left, "DamagePercentIncrease")));
            }
            if pair.right >= 0 {
                let names = ["boss_life", "boss_damage", "boss_item_quantity", "boss_item_rarity"];
                for key2, k in ["BossLifePercentIncrease", "BossDamagePercentIncrease", "BossIncItemQuantity", "BossIncItemRarity"] { raw_field(r, names[k], str(integer_at(b, pair.right, key2))); }
            }
        }
        end_row(r);
    }
    finish_rows(r, out, if life { "monster_life_scaling" } else { "monster_map_multipliers" });
}
fn monster_module(t: game::Table[:], first: bool, out: Drafts&) {
    scaling(t[3], t[4], first, false, out);
    if first { scaling(t[5], t[6], first, true, out); }
    let base = t[0]; let types = t[1]; let resist = t[2];
    var stats = rows(first);
    for i in base.count {
        let level, valid = parse_int(text_at(base, i, "DisplayLevel")); if !valid { fail("Invalid monster level."); }
        begin_row(stats); raw_field(stats, "level", str(level));
        let damage = base.cells(i, base.column("Damage")); let value, ok = damage.number(0); if !ok { fail("Invalid monster damage."); }
        decimal_field(stats, "damage", value);
        let names = ["evasion", "armour", "accuracy", "life", "experience", "summon_life"];
        for col, j in ["Evasion", "Armour", "Accuracy", "MonsterLife", "Experience", if first { "MinionLife" } else { "AllyLife" }] { raw_field(stats, names[j], str(integer_at(base, i, col))); }
        end_row(stats);
    }
    finish_rows(stats, out, "monster_base_stats");
    var res = rows(first); let elements = ["Fire", "Cold", "Lightning", "Chaos"];
    for i in resist.count {
        begin_row(res); string_field(res, "id", text_at(resist, i, "Id"));
        if first {
            let prefixes = ["part1_", "part2_", "maps_"];
            for tier, j in ["Normal", "Cruel", "Merciless"] { for elem in elements {
                raw_field(res, str(prefixes[j], folded(elem)), str(integer_at(resist, i, str(elem, tier))));
            } }
        } else {
            for elem in elements { for j in 5 {
                let name = str(elem, j + 1); let xs = list_at(resist, i, name); var vals = str("{");
                for k in xs.count { if k > 0 { vals.push(','); } format(vals, "\n\t\t\t", xs.integer(k)); }
                if xs.count == 0 { vals.push(10); }
                vals.append("\n\t\t}"); raw_field(res, folded(name), vals);
            } }
        }
        end_row(res);
    }
    finish_rows(res, out, "monster_resistances");
    var classes = rows(first);
    for i in types.count {
        begin_row(classes); string_field(classes, "id", text_at(types, i, "Id"));
        if first {
            let ref_id = reference(types, i, "Resistances"); if ref_id >= 0 { string_field(classes, "monster_resistance_id", text_at(resist, ref_id, "Id")); }
        }
        let names = ["armour_multiplier", "evasion_multiplier", "energy_shield_multiplier", "damage_spread"];
        for col, j in ["Armour", "Evasion", "EnergyShieldFromLife", "DamageSpread"] {
            if first && j == 2 { continue; }
            let n: f64 = integer_at(types, i, col); decimal_field(classes, names[j], n / 100);
        }
        if !first {
            let refs = list_at(types, i, "MonsterResistances"); var values = str("{");
            for j in refs.count { if j > 0 { values.push(','); } format(values, "\n\t\t\t", lua_quote(text_at(resist, refs.integer(j), "Id"))); }
            if refs.count == 0 { values.push(10); }
            values.append("\n\t\t}"); raw_field(classes, "monster_resistance_ids", values);
        }
        end_row(classes);
    }
    finish_rows(classes, out, "monster_types");
}
fn joined_module(root: u8[:], build: u8[:], lang: u8[:], id: i64, topic: u8[:], out: Drafts&) {
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var loaded: game::Table[>..] = [];
    if topic == "minimap" {
        let names = ["MinimapIcons"];
        wiki_tables(root, build, lang, id, names[..], 1, data, fields, loaded); minimap(loaded[0], id == 1, out);
    } else if topic == "monster" {
        let names = ["DefaultMonsterStats", "MonsterTypes", "MonsterResistances", "MonsterMapDifficulty", "MonsterMapBossDifficulty", "MagicMonsterLifeScalingPerLevel", "RareMonsterLifeScalingPerLevel"];
        let n = if id == 1 { 7 } else { 5 };
        wiki_tables(root, build, lang, id, names[..n], n, data, fields, loaded);
        monster_module(loaded[..], id == 1, out);
    } else {
        let names = ["BestiaryRecipes", "BestiaryRecipeComponent", "BestiaryRecipeCategories", "BestiaryFamilies", "BestiaryGroups", "BestiaryGenus", "Mods", "BestiaryCapturableMonsters", "Rarity", "MonsterVarieties"];
        wiki_tables(root, build, lang, id, names[..], 3, data, fields, loaded); bestiary(loaded[..], out);
    }
}

fn minimap(t: game::Table&, first: bool, out: Drafts&) {
    var icons = rows(first); var lookup = str("local data = {\n");
    let id_col = t.column("Id");
    var seen = dictionary<const u8[:], bool> {}; var keys: u8[>..] = [];
    for i in t.count {
        let id = retain(keys, field_text(t, i, id_col));
        if seen.contains(id) { fail(str("Duplicate lookup ID: ", id)); }
        seen.insert(id, true);
        begin_row(icons); string_field(icons, "id", id); end_row(icons);
        format(lookup, "\t", lua_key(id), " = ", i + 1, if first { ", \n" } else { ",\n" });
    }
    finish_rows(icons, out, "minimap_icons"); lookup.append("}\nreturn data");
    page(out, if first { "minimap_icons_lookup.lua" } else { "lua_module_minimap_icons_lookup.lua" }, lookup);
}
