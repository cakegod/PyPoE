import std;
import dictionary;
import module_leagues;
import module_bench;
import module_harvest;
import module_packs;
import module_quests;
import module_mercenaries;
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
    if r.first { raw_field(r, key, first_quote(value, true)); }
    else { raw_field(r, key, module_string(value)); }
}
fn module_page(out: Drafts&, first: bool, file: u8[:], route: u8[:], body: u8[:]) {
    page_review(out, str(if first { "" } else { "lua_module_" }, file, ".lua"), body, "", str("Module:", route));
}
fn close_rows(r: Rows&) {
    if !r.first { if r.count == 0 { r.body.push('\n'); } r.body.push('\n'); }
    r.body.append("}\nreturn data");
}
fn finish_rows(r: Rows&, out: Drafts&, name: u8[:]) {
    close_rows(r); page(out, str(if r.first { "" } else { "lua_module_" }, name, ".lua"), r.body);
}
fn finish_rows(r: Rows&, out: Drafts&, group: u8[:], name: u8[:], prefix: u8[:] = "") {
    close_rows(r); module_page(out, r.first, str(prefix, name), str(group, "/", name), r.body);
}
fn decimal_field(r: Rows&, key: u8[:], value: f64) {
    var b: u8[64] = [0; 64]; let n = decimal(value, b);
    if n == 0 { fail("Invalid module number."); }
    if contains(b[..n], '.') || contains(b[..n], 'e') { raw_field(r, key, b[..n]); }
    else { raw_field(r, key, str(b[..n], ".0")); }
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
    var book = game::Descriptions {};
    let file_id = load_csd(book, root, csd, lang, index);
    custom_descriptions(book, first, lang);
    var links = game::Links {};
    if first && lang == "English" { links.init_links(true); }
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
            let stats = [game::Stat { id, n, n }];
            var hits: i64[>..] = [];
            book.match_groups(file_id, stats, false, hits);
            for hit in hits {
                var low: i64[>..] = []; var high: i64[>..] = [];
                let rule, missing = game::select_rule(book.groups[hit], stats, false, low, high);
                let text, valid = game::render_stat(rule.template, rule.modifiers, low, high);
                if valid && text.len > 0 {
                    if label.len > 0 { label.append("<br>"); }
                    label.append(links.keywords(links.english(text), first, true));
                }
            }
            string_field(r, "stat_text", label); end_row(r);
        }
        finish_rows(r, out, "Data tables", str(if first { name } else if i == 0 { "character" } else { "monster" }, "_stats"));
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
        if desc.len > 0 { var links = game::Links {}; string_field(a, "subheader", links.keywords(desc, true)); }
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
    finish_rows(a, out, "Bestiary", "recipes", "bestiary_"); finish_rows(b, out, "Bestiary", "components", "bestiary_"); finish_rows(links, out, "Bestiary", "recipe_components", "bestiary_");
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
    finish_rows(r, out, "Monster", if life { "monster_life_scaling" } else { "monster_map_multipliers" });
}
fn monster_module(t: game::Table[:], first: bool, out: Drafts&) {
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
    finish_rows(classes, out, "Monster", "monster_types");
    finish_rows(res, out, "Monster", "monster_resistances");
    finish_rows(stats, out, "Monster", "monster_base_stats");
    scaling(t[3], t[4], first, false, out);
    if first { scaling(t[5], t[6], first, true, out); }
}
fn module_drafts(root: u8[:], build: u8[:], lang: u8[:], id: i64, topic: u8[:], out: Drafts&) -> i64 {
    var none = Drafts { [], [] }; return module_drafts(root, build, lang, id, topic, out, none, false);
}
fn module_drafts(root: u8[:], build: u8[:], lang: u8[:], id: i64, topic: u8[:], out: Drafts&, art: Drafts&, images: bool) -> i64 {
    var data: u8[>..] = []; var fields: game::Column[>..] = []; var loaded: game::Table[>..] = [];
    if topic == "ot" { object_stats(root, id == 1, lang, out); }
    else if id == 2 && (topic == "tags" || topic == "gemtags" || topic == "keywords") {
        let names = [if topic == "tags" { "Tags" } else if topic == "gemtags" { "GemTags" } else { "KeywordPopups" }];
        wiki_tables(root, build, lang, id, names[..], 1, data, fields, loaded);
        if topic == "keywords" { return keyword_module(loaded[0], out); }
        tag_module(loaded[0], topic == "gemtags", out);
    } else if id == 2 && topic == "packs" {
        let names = ["MonsterPacks", "MonsterPackEntries", "MonsterVarieties", "WorldAreas"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        return pack_module(loaded[..], out);
    } else if id == 1 && topic == "packs" {
        let names = ["MonsterPacks", "MonsterPackEntries", "MonsterVarieties", "WorldAreas", "NecropolisPacks", "CorpseTypeTags", "Tags", "Mods", "ItemisedNecropolisPacks", "BaseItemTypes"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        legacy_packs(loaded[..], out);
    } else if id == 1 && topic == "synthesis" {
        let names = ["SynthesisAreas", "SynthesisGlobalMods", "Mods"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        synthesis_module(loaded[..], out);
    } else if id == 1 && (topic == "heist" || topic == "pantheon" || topic == "mercenaries") {
        var names: const u8[:][>..] = [];
        if topic == "heist" { for k in ["HeistAreas", "WorldAreas", "HeistJobs", "BaseItemTypes", "HeistNPCs", "MonsterVarieties", "HeistNPCStats", "Stats", "ClientStrings"] { names.push(k); } }
        else if topic == "pantheon" { for k in ["PantheonPanelLayout", "PantheonSouls", "WorldAreas", "MonsterVarieties", "BaseItemTypes", "Stats", "ClientStrings"] { names.push(k); } }
        else { for k in ["MercenaryClasses", "MercenaryAttributes", "MercenaryBuilds", "MercenarySkills", "Tags", "MercenaryWieldableTypes", "ItemClasses", "MercenaryBuildExtraStats", "Stats", "MercenaryBuildStatsCategories", "GrantedEffects", "MercenarySupportCounts", "MercenarySupports", "MercenarySkillFamilies", "MercenarySupportFamilies", "ClientStrings"] { names.push(k); } }
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        translated_modules(root, build, lang, topic, names[..], loaded[..], out, art, images);
    } else if id == 1 && topic == "harvest" {
        let names = ["HarvestCraftOptions", "BaseItemTypes", "Words", "ItemClassCategories"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        harvest_module(loaded[..], out);
    } else if id == 1 && topic == "crafting-bench" {
        let names = ["CraftingBenchOptions", "HideoutNPCs", "NPCs", "NPCMaster", "Mods", "ItemClasses", "RecipeUnlockDisplay", "WorldAreas", "CraftingItemClassCategories", "CraftingBenchSortCategories", "BaseItemTypes"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        bench_modules(loaded[..], out);
    } else if id == 1 && topic == "delve" {
        let names = ["DelveLevelScaling", "DelveResourcePerLevel", "DelveUpgrades", "DelveCraftingModifiers", "Stats", "BaseItemTypes", "Mods", "DelveCraftingTags", "Tags"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        delve_module(loaded[..], out);
    } else if id == 1 && topic == "blight" {
        let names = ["BlightCraftingRecipes", "BlightCraftingResults", "BlightCraftingTypes", "BlightCraftingItems", "BaseItemTypes", "Mods", "PassiveSkills", "BlightTowers", "BlightTowersPerLevel"];
        wiki_tables(root, build, lang, id, names[..], names.len, data, fields, loaded);
        blight_module(loaded[..], out);
    } else if topic == "minimap" {
        let names = ["MinimapIcons"];
        wiki_tables(root, build, lang, id, names[..], 1, data, fields, loaded); minimap(loaded[0], id == 1, out);
    } else if topic == "monster" {
        let names = ["DefaultMonsterStats", "MonsterTypes", "MonsterResistances", "MonsterMapDifficulty", "MonsterMapBossDifficulty", "MagicMonsterLifeScalingPerLevel", "RareMonsterLifeScalingPerLevel"];
        let n = if id == 1 { 7 } else { 5 };
        wiki_tables(root, build, lang, id, names[..n], n, data, fields, loaded);
        monster_module(loaded[..], id == 1, out);
    } else if id == 1 && topic == "bestiary" {
        let names = ["BestiaryRecipes", "BestiaryRecipeComponent", "BestiaryRecipeCategories", "BestiaryFamilies", "BestiaryGroups", "BestiaryGenus", "Mods", "BestiaryCapturableMonsters", "Rarity", "MonsterVarieties"];
        wiki_tables(root, build, lang, id, names[..], 3, data, fields, loaded); bestiary(loaded[..], out);
    } else { fail(str("Unsupported PoE ", id, " Lua module: ", topic)); }
    return 0;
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
    finish_rows(icons, out, "Minimap", "minimap_icons"); lookup.append("}\nreturn data");
    module_page(out, first, "minimap_icons_lookup", "Minimap/minimap_icons_lookup", lookup);
}

// Keywords use the same editorial overrides as the native stat translator.
fn module_string(s: u8[:], br: bool = true) -> u8[>..] {
    var text = str("");
    for c in s {
        if c == '\r' { continue; }
        if br && c == '\n' { text.append("<br>"); } else { text.push(c); }
    }
    return lua_quote(text);
}
fn keyword_module(t: game::Table&, out: Drafts&) -> i64 {
    var ids = dictionary<const u8[:], i64> {}; var keys: u8[>..] = [];
    var lookup = str("local data = {\n");
    for i in t.count {
        let id = retain(keys, text_at(t, i, "Id"));
        if trim(id).len == 0 || !ids.insert(id, i) { fail(str("Empty or duplicate keyword ID: ", id)); }
        format(lookup, "\t", lua_key(id), " = ", i + 1, ",\n");
    }
    var rules = dictionary<i64, const u8[:]> {}; var skipped = 0;
    for line in split(embed_file("game/data/keywords.tsv"), '\n') {
        if line.len == 0 { continue; }
        let id, values, fields = split_once(line, '\t');
        var row = ids.get(id);
        if !row && (id == "HitDamage" || id == "SurpassChance") {
            let alias = ids.get(if id == "HitDamage" { "Hit" } else { "Surpassing" });
            if alias && text_at(t, alias, "Term") == (if id == "HitDamage" { "Hit Damage" } else { "Surpassing Chance" }) { row .= alias; }
        }
        if !row { skipped++; continue; }
        if fields { rules.insert(row, values); }
    }
    var r = rows(false);
    for i in t.count {
        begin_row(r); string_field(r, "id", text_at(t, i, "Id"));
        let keys = ["title", "desc"];
        for key, j in ["Term", "Definition"] {
            let s = text_at(t, i, key);
            if s.len > 0 { raw_field(r, keys[j], module_string(s)); }
        }
        let values = rules.get(i);
        if values {
            let base, more, linked = split_once(values, '\t');
            if base == "-" { raw_field(r, "no_link", "true"); }
            else if base.len > 0 { string_field(r, "default", base); }
            if linked {
                var links = str("{");
                for part, j in split(more, '\t') {
                    if j > 0 { links.push(','); }
                    let name, target, paired = split_once(part, '|');
                    if paired { format(links, "\n\t\t\t{\n\t\t\t\t", module_string(name), ",\n\t\t\t\t", module_string(target), "\n\t\t\t}"); }
                    else { format(links, "\n\t\t\t", module_string(name)); }
                }
                links.append("\n\t\t}"); raw_field(r, "links", links);
            }
        }
        end_row(r);
    }
    finish_rows(r, out, "Keyword", "keywords");
    lookup.append("}\nreturn data"); module_page(out, false, "keywords_lookup", "Keyword/keywords_lookup", lookup);
    return skipped;
}

struct MemberList { count: i64 = 0, body: u8[>..] = [] }
fn begin_member(list: MemberList&) {
    if list.count > 0 { list.body.push(','); }
    list.body.append("\n\t\t\t{\n"); list.count++;
}
fn member_field(list: MemberList&, key: u8[:], value: u8[:]) {
    format(list.body, "\t\t\t\t", key, " = ", value, ",\n");
}
fn finish_member(list: MemberList&) { list.body.append("\t\t\t}"); }
fn monster_member(list: MemberList&, monsters: game::Table&, i: i64) {
    begin_member(list);
    member_field(list, "monster_id", module_string(text_at(monsters, i, "Id"), false));
    member_field(list, "name", module_string(text_at(monsters, i, "Name"), false));
}
fn pack_list(out: u8[>..]&, key: u8[:], list: MemberList&) {
    format(out, "\t\t", key, " = {", if list.count == 0 { "\n" } else { "" }, list.body, "\n\t\t},\n");
}
fn pack_module(t: game::Table[:], out: Drafts&) -> i64 {
    let packs = t[0]; let entries = t[1]; let monsters = t[2]; let areas = t[3];
    var by_pack = game::Reader {}; by_pack.load(entries);
    let rel = by_pack.physical("MonsterPacksKey"); if rel < 0 { fail("Missing MonsterPacksKey."); }
    by_pack.build_index(rel, true);
    var body = str("local data = {\n"); var keys: u8[>..] = [];
    var seen = dictionary<const u8[:], bool> {}; var skipped = 0;
    for i in packs.count {
        let id = retain(keys, text_at(packs, i, "Id"));
        if trim(id).len == 0 || !seen.insert(id, true) { fail(str("Empty or duplicate pack ID: ", id)); }
        format(body, "\t", lua_key(id), " = {\n\t\tid = ", module_string(id, false), ",\n");
        let labels = ["min_count", "max_count", "boss_count", "boss_chance"];
        for key, k in ["MinCount", "MaxCount", "BossCount", "BossMonsterSpawnChance"] {
            format(body, "\t\t", labels[k], " = ", integer_at(packs, i, key), ",\n");
        }
        var places = MemberList {};
        let region = list_at(packs, i, "WorldAreas");
        for j in region.count {
            let row = region.integer(j); let key = text_at(areas, row, "Id"); if key == "NULL" { continue; }
            begin_member(places); member_field(places, "area_id", module_string(key, false));
            member_field(places, "name", module_string(text_at(areas, row, "Name"), false)); finish_member(places);
        }
        pack_list(body, "areas", places);
        var members = MemberList {}; var missing = MemberList {};
        let hits = by_pack.lookup(i);
        for j in hits.count {
            let row = hits.at(j).index;
            let monster = reference(entries, row, "MonsterVarietiesKey"); let weight = integer_at(entries, row, "Weight");
            if monster < 0 {
                begin_member(missing); member_field(missing, "position", str(j + 1));
                member_field(missing, "entry_id", module_string(text_at(entries, row, "Id"), false));
                member_field(missing, "weight", str(weight)); finish_member(missing); skipped++;
            } else {
                monster_member(members, monsters, monster);
                member_field(members, "weight", str(weight)); finish_member(members);
            }
        }
        pack_list(body, "monsters", members);
        if missing.count > 0 { pack_list(body, "unresolved_monsters", missing); }
        var bosses = MemberList {};
        let boss = list_at(packs, i, "BossMonsters");
        for j in boss.count { monster_member(bosses, monsters, boss.integer(j)); finish_member(bosses); }
        pack_list(body, "boss_monsters", bosses);
        let plus = list_at(packs, i, "AdditionalMonsters"); let counts = list_at(packs, i, "AdditionalCounts");
        var additional = MemberList {};
        if plus.count != counts.count {
            skipped++; body.append("\t\tunpaired_additional_counts = {");
            for j in counts.count { if j > 0 { body.push(','); } format(body, "\n\t\t\t", counts.integer(j)); }
            if counts.count == 0 { body.push('\n'); }
            body.append("\n\t\t},\n");
        }
        for j in plus.count {
            monster_member(additional, monsters, plus.integer(j));
            if plus.count == counts.count { member_field(additional, "count", str(counts.integer(j))); }
            finish_member(additional);
        }
        pack_list(body, "additional_monsters", additional); body.append("\t},\n");
    }
    body.append("}\nreturn data"); module_page(out, false, "monster_packs", "Monster_packs/data", body);
    return skipped;
}

fn module_batch(root: u8[:], build: u8[:], lang: u8[:], id: i64, topic: u8[:], job: BatchPages&) {
    var drafts = Drafts { [], [] };
    job.skipped += module_drafts(root, build, lang, id, topic, drafts);
    for draft in drafts.pages { add_batch_entry(job, draft.out, draft.body, draft.hold, false); }
}
