// Independent of the renderers and of patch predictions. English PoE 2 only.
import gems from "../gems";
import game from "../game";
import profiling from "../profiling";
import storage from "../storage";
import source from "../source";
import dictionary;
import os;
import std;
import json;

struct Rule { table: i64, col: game::Column, scale: i64, element: i64, bonus: i64 = 0 }

fn audit(build: u8[:], root: u8[:], topic: u8[:], path: u8[:], names: const u8[:][:]) {
    var paths: u8[][>..] = [];
    for name in names { paths.push(str("Data/Balance/", name, ".datc64")); }
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index) { abort("bad client index"); }
    var data:   u8[>..]          = []; var fields: game::Column[>..] = [];
    var tables: game::Table[>..] = []; var ids = game::RowIndex {}; var skills = game::RowIndex {};
    var alternate = game::RowIndex {};
    var owners: i32[>..] = [];
    for file, i in paths {
        let name = names[i];
        var raw: u8[>..] = [];
        if !storage::load(root, file, index, raw) { abort(name); }
        let start_data = data.len; let start_cols = fields.len;
        data.append(raw); fields.append(game::schema(2, build, name));
        let t = game::open_dat(data[start_data..], fields[start_cols..], 8);
        if t.width == 0 { abort(name); }
        tables.push(t);
        if i == 0 { if !ids.build(t, t.column("Id")) { abort(name); } }
        else if name == "AlternatePassiveSkills" { if !alternate.build(t, t.column("Id")) { abort(name); } }
        else if name == "GrantedEffects" { if !skills.build(t, t.column("Id")) { abort(name); } }
        else if topic == "item" || name == "SkillGems" {
            let start = owners.len; owners.resize(start + tables[0].count, -1);
            let key = t.column("BaseItemType");
            if key.encoding != "ref|out" { abort(name); }
            for row in t.count {
                let xs = t.cells(row, key); if xs.missing(0) { continue; }
                let base = xs.integer(0);
                if base < 0 || base >= tables[0].count || owners[start + base] != -1 { abort(name); }
                owners[start + base] = row as i32;
            }
        }
    }
    let reverse = topic == "mod" || topic == "passive";
    var counts = profiling::StatCoverage {}; var extra = 0;
    var seen: bool[>..] = []; if reverse { seen.resize(tables[0].count + alternate.count(), false); }
    var rules = dictionary<const u8[:], Rule> {}; var keys: u8[>..] = [];
    fn register(key: u8[:], column: u8[:], table: i64 = 0, scale: i64 = 1, element: i64 = 0) {
        let c = tables[table].column(column);
        if c.encoding != (if c.many { "ref|list|int" } else { "int" }) { abort(column); }
        let start = keys.len; keys.append(key);
        if !rules.insert(keys[start..], Rule { table, c, scale, element }) { abort(key); }
    }
    if topic == "mod" {
        register("required_level", "Level"); register("domain", "Domain"); register("generation_type", "GenerationType");
        for i in 1..9 {
            register(str("stat", i, "_min"), str("Stat", i, "Min"));
            register(str("stat", i, "_max"), str("Stat", i, "Max"));
        }
        for j in 2 {
            let col = if j == 0 { "SpawnWeight_Values" } else { "GenerationWeight_Values" };
            let c = tables[0].column(col); var max = 0;
            for row in tables[0].count {
                let xs, ok = tables[0].list(row, c);
                if !ok { abort(col); }
                if xs.count > max { max = xs.count; }
            }
            for i in max { register(str(if j == 0 { "spawn_weight" } else { "generation_weight" }, i + 1, "_value"), col, 0, 1, i); }
        }
    } else if topic == "passive" {
        register("random_stats_min", "RandomMin", 3); register("random_stats_max", "RandomMax", 3);
        for i in 1..7 {
            register(str("stat", i, "_min"), str("Stat", i, "Min"), 3);
            register(str("stat", i, "_max"), str("Stat", i, "Max"), 3);
        }
        for i in 1..8 { register(str("stat", i, "_value"), str("Stat", i, "Value")); }
    } else if topic == "gem" {
        register("size_x", "Width"); register("size_y", "Height");
        register("gem_tier", "CraftingLevel", 1); register("strength_percent", "StrengthRequirementPercent", 1);
        register("intelligence_percent", "IntelligenceRequirementPercent", 1); register("dexterity_percent", "DexterityRequirementPercent", 1);
        register("cast_time", "CastTime", 2, 1000);
    }
    else {
        register("size_x", "Width"); register("size_y", "Height"); register("drop_level", "DropLevel");
        register("required_strength", "ReqStr", 1); register("required_dexterity", "ReqDex", 1); register("required_intelligence", "ReqInt", 1);
        register("physical_damage_min", "DamageMin", 2); register("physical_damage_max", "DamageMax", 2);
        register("weapon_range", "RangeMax", 2, 10); register("attack_speed", "Speed", 2, -1);
        register("critical_strike_chance", "CritChance", 2, 100); register("reload_time", "ReloadTime", 2, 1000);
        register("movement_speed", "IncreasedMovementSpeed", 3, 100);
        for col, i in ["Armour", "Evasion", "EnergyShield", "Ward"] {
            for suffix in ["_min", "_max"] { register(str(["armour", "evasion", "energy_shield", "ward"][i], suffix), col, 3); }
        }
        register("block", "Block", 4); register("flask_life", "LifePerUse", 5); register("flask_mana", "ManaPerUse", 5);
        register("flask_duration", "RecoveryTime", 5, 10);
    }

    var timing = dictionary<u64, i32> {}; var stats = dictionary<u64, i32> {}; var xp = dictionary<u64, i32> {};
    var progression = dictionary<const u8[:], Rule> {};
    var skipped = 0;
    var qualities = game::RowLinks {}; var gems = profiling::GemCoverage {};
    var stat_ids: const u8[:][>..] = []; var stat_bytes: u8[>..] = [];
    if topic == "gem" {
        qualities.build(tables[2].count, tables[7], "GrantedEffect");
        let key = tables[8].column("Id");
        for row in tables[8].count {
            let name, ok = tables[8].text(row, key); if !ok { abort("Stats.Id"); }
            let start = stat_bytes.len; stat_bytes.append(name); stat_ids.push(stat_bytes[start..]);
        }
        fn axis(i: i64, owner: u8[:], level: u8[:], rows: dictionary<u64, i32>&) {
            let t = tables[i]; let a = t.column(owner); let b = t.column(level);
            if a.encoding != "ref|out" || b.encoding != "int" || !profiling::pair_index(t, a, b, 2147483648, 2147483648, rows) { abort(names[i]); }
        }
        axis(3, "GrantedEffect", "Level", timing);
        axis(4, "StatSet", "GemLevel", stats);
        axis(5, "ItemExperienceType", "ItemCurrentLevel", xp);
        fn property(key: const u8[:], i: i64, column: u8[:], scale: i64 = 1, bonus: i64 = 0) {
            let col = tables[i].column(column);
            if col.encoding != (if key == "cost_amounts" { "ref|list|int" } else { "int" }) { abort(column); }
            progression.insert(key, Rule { i, col, scale, 0, bonus });
        }
        property("cost_amounts", 3, "CostAmounts"); property("cooldown", 3, "Cooldown", 1000);
        property("stored_uses", 3, "StoredUses"); property("cost_multiplier", 3, "CostMultiplier");
        property("spirit_reservation_flat", 3, "Reservation"); property("attack_speed_multiplier", 3, "AttackSpeedMultiplier", 1, 100);
        property("damage_multiplier", 4, "BaseMultiplier", 100, 10000); property("level_requirement", 5, "Level");
    }
    var book = game::Descriptions {};
    var links = game::Links {};
    let domains = game::mod_domains(false, build);
    var csds: u8[][>..] = [];
    var client = storage::Index {};
    if topic == "mod" {
        links.init_links(false); links.keyword_terms(tables[2]);
        for domain in domains { csds.push(str("Data/StatDescriptions/", game::mod_csd(false, domain, 0))); }
        csds.push(str("Data/StatDescriptions/endgame_map_stat_descriptions.csd"));
        if !storage::index_data(root, csds[..], client) { abort("description index"); }
    }
    var text: u8[>..] = []; var drafts = profiling::ItemDrafts {};
    if !read_file(path, text) || !drafts.index_items(text, topic) { abort(path); }
    var passed = 0; var failed = 0; var missing = 0; var covered = 0;
    for id in drafts.ids {
        let page = drafts.pages.get(id); var f = profiling::DraftFields {};
        if !page || !f.parse_fields(page) { abort(id); }
        var base = -1;
        if topic == "gem" { let metadata = f.values.get("metadata_id"); if metadata { base = ids.lookup(metadata); } }
        else { base = ids.lookup(id); }
        let alt = topic == "passive" && base < 0;
        if alt { base = alternate.lookup(id); }
        if reverse {
            if base < 0 { extra++; print("extra_draft\t", topic, "\t", id); }
            else if alt { seen[tables[0].count + base] = true; counts.check_slots("alternate", tables[3..], base, id, f); }
            else {
                seen[base] = true;
                var file = -1;
                if topic == "mod" {
                    let cell = tables[0].cells(base, tables[0].column("Domain"));
                    let domain = cell.integer(0);
                    if domain > 0 && domain <= domains.len {
                        let generation = tables[0].cells(base, tables[0].column("GenerationType"));
                        let path = str("Data/StatDescriptions/", game::mod_csd(false, domains[domain - 1], generation.integer(0)));
                        var err: u8[>..] = [];
                        file = read_stat_file(book, root, path, "English", client, err, true);
                        if domains[domain - 1] == "area" { read_stat_file(book, root, "Data/StatDescriptions/endgame_map_stat_descriptions.csd", "English", client, err, true); }
                        if err.len > 0 { abort(err); }
                    }
                }
                counts.check_slots(topic, tables, base, id, f, book, file, links);
            }
        }
        let prior = passed + failed + missing;
        for key in f.names {
            let hit = rules.get(key); guard hit else { continue; }
            var rule = hit;
            let value = f.values.get(key); guard value else { abort(key); }
            var row = base;
            if topic == "passive" {
                if alt != (rule.table == 3) { row = -1; }
                else if !alt {
                    let links, valid = tables[0].list(base, tables[0].column("Stats"));
                    let slot = (key[4] - '1') as i64;
                    if !valid { row = -1; }
                    else if slot >= links.count {
                        let buff, element = profiling::buff_slot(tables[0], tables[1], base, slot);
                        row = buff; rule = Rule { 1, tables[1].column("Buff_StatValues"), 1, element };
                    }
                }
            } else if topic == "gem" && rule.table == 2 {
                let skill = f.values.get("skill_id"); row = if skill { skills.lookup(skill) } else { -1 };
            } else if rule.table > 0 && base >= 0 { row = owners[(rule.table - 1) * tables[0].count + base]; }
            let i = rule.table;
            if topic == "gem" && i == 1 && ends_with(key, "_percent") && row >= 0 {
                var total = 0;
                for name in ["StrengthRequirementPercent", "DexterityRequirementPercent", "IntelligenceRequirementPercent"] {
                    let weight = tables[i].cells(row, tables[i].column(name));
                    if weight.missing(0) || weight.integer(0) < 0 { abort(name); }
                    total += weight.integer(0);
                }
                let xs = tables[i].cells(row, rule.col);
                if total != 100 { print("weight_total\t", id, "\t", total); }
                if total > 0 && profiling::matches_number(value, xs.integer(0) * 100 / total, 1) { passed++; continue; }
            } else if profiling::matches_cell(value, tables[i], row, rule.col, rule.element, rule.scale) { passed++; continue; }
            let xs, ok = tables[i].values(row, rule.col);
            let absent = !ok || xs.missing(rule.element);
            if absent { missing++; } else { failed++; }
            var encoded: u8[>..] = []; json::format_string(encoded, id); encoded.push('\t'); json::format_string(encoded, value);
            print(if absent { "no_source" } else { "disagreement" }, "\t", topic, "\t", key, "\t", encoded, "\t", names[i], "\t", row, "\t", rule.col.name,
                  "\t", rule.element, "\t", if absent { str("-") } else { str(xs.integer(rule.element)) }, "\t", rule.scale);
        }
        var levels: profiling::LevelProperty[>..] = [];
        if topic == "gem" && !f.level_properties(levels) { abort(id); }
        let category = f.values.get("class_id");
        let uncut = category && starts_with(category, "Uncut") && !f.values.contains("skill_id");
        if topic == "gem" && !uncut {
            let skill = f.values.get("skill_id"); let effect = if skill { skills.lookup(skill) } else { -1 };
            let gem = if base >= 0 { owners[base] as i64 } else { -1 };
            let set = tables[2].cells(effect, tables[2].column("StatSet"));
            let experience = tables[1].cells(gem, tables[1].column("ItemExperienceType"));
            var slots: profiling::LevelProperty[>..] = [];
            if !f.gem_slots(slots) || set.missing(0) { abort(id); }
            var quality: profiling::StatSum[>..] = [];
            qualities.rows(effect) { r => gems.add_vector(quality, tables[7], r, "Stats", "StatsValuesPermille", id); };
            gems.verify_sums(quality, stat_ids, slots, id, -1);
            let owner_key = (set.integer(0) as u64) << 32;
            let support = tables[2].cells(effect, tables[2].column("IsSupport"));
            var count = 0;
            while count < 20 && stats.contains(owner_key | ((count + 1) as u64)) { count++; }
            if support.integer(0) != 0 && count < 20 { count = min(count, 1); }
            var first = 1;
            var placeholder = false;
            if support.integer(0) == 0 && !experience.missing(0) {
                let kind, ok = tables[9].text(experience.integer(0), tables[9].column("Id")); if !ok { abort(id); }
                if kind == "GemProgressionSingleLevel" { count = min(count, 1); }
                if starts_with(kind, "FixedLevel") {
                    let n, valid = parse_int(kind[10..]);
                    if !valid || n < 1 || n > 20 || !xp.contains(((experience.integer(0) as u64) << 32) | (n as u64)) { abort(id); }
                    first = n; count = 1;
                    placeholder = !stats.contains(owner_key | (n as u64));
                }
            }
            if count == 0 { abort(id); }
            var durations: i64[21]                 = [0; 21];
            var fixed:     profiling::StatSum[>..] = [];
            gems.add_vector(fixed, tables[6], set.integer(0), "ImplicitStats", "", id);
            gems.add_vector(fixed, tables[6], set.integer(0), "ConstantStats", "ConstantStatsValues", id);
            for i in count {
                let n = first + i;
                let r = stats.get(owner_key | ((if placeholder { 1 } else { n }) as u64)); guard r else { abort(id); }
                if placeholder && !empty_gem_level(tables[4], r) { abort(id); }
                var sums: profiling::StatSum[>..] = []; sums.append(fixed);
                gems.add_vector(sums, tables[4], r, "FloatStats", "BaseResolvedValues", id);
                gems.add_vector(sums, tables[4], r, "AdditionalStats", "AdditionalStatsValues", id);
                durations[n] = gems.verify_sums(sums, stat_ids, slots, id, n);
            }
            let static_duration = f.values.get("static_duration");
            if static_duration { levels.push(profiling::LevelProperty { 0, "duration", static_duration }); }
            let compact = f.values.get("gem_static");
            if compact {
                for line in split(compact, '\n') {
                    let key, value, ok = split_once(line, ';');
                    if ok && trim(key) == "duration" { levels.push(profiling::LevelProperty { 0, "duration", trim(value) }); }
                }
            }
            for cell in levels {
                let level = cell.level; let key = cell.key; let value = cell.value;
                if key == "duration" {
                    let valid = count > 0 && (level == 0 || (level >= first && level < first + count));
                    let expected = if valid { durations[if level == 0 { first } else { level }] } else { 0 };
                    if valid && profiling::matches_number(value, expected, 1000) && (level != 0 || all(durations[first..first + count]) { it == expected }) { passed++; continue; }
                    if valid { failed++; } else { missing++; }
                    print("calculation_gap\t", id, "\t", level, "\t", key, "\t", value, "\t", expected, "\tms"); continue;
                }
                var attribute = false;
                for attr, j in ["strength_requirement", "dexterity_requirement", "intelligence_requirement"] {
                    if key != attr { continue; }
                    attribute = true;
                    let col = ["StrengthRequirementPercent", "DexterityRequirementPercent", "IntelligenceRequirementPercent"][j];
                    let weight = tables[1].cells(gem, tables[1].column(col));
                    let row = xp.get(((experience.integer(0) as u64) << 32) | (level as u64));
                    let need = tables[5].cells(if row { row as i64 } else { -1 }, tables[5].column("Level"));
                    let expected = profiling::attribute_need(need.integer(0), weight.integer(0));
                    if experience.missing(0) || need.missing(0) || weight.missing(0) || expected < 0 { missing++; }
                    else if profiling::matches_number(value, expected, 1) { passed++; continue; }
                    else { failed++; }
                    print("calculation_gap\t", id, "\t", level, "\t", key, "\t", value, "\t", expected, "\t", col);
                }
                if attribute { continue; }
                let rule = progression.get(key); guard rule else { skipped++; continue; }
                let i = rule.table;
                var owner = effect;
                if i == 4 { owner = if set.missing(0) { -1 } else { set.integer(0) }; }
                if i == 5 { owner = if experience.missing(0) { -1 } else { experience.integer(0) }; }
                var row = -1;
                if owner >= 0 && owner <= 2147483647 {
                    let pair = ((owner as u64) << 32) | (level as u64);
                    let hit = if i == 3 { timing.get(pair) } else if i == 4 { stats.get(pair) } else { xp.get(pair) };
                    if hit { row = hit; }
                }
                let cells, ok = tables[i].values(row, rule.col);
                if ok && profiling::level_numbers(value, cells, rule.scale, rule.bonus) { passed++; continue; }
                if !ok { missing++; } else { failed++; }
                var encoded: u8[>..] = []; json::format_string(encoded, id); encoded.push('\t'); json::format_string(encoded, value);
                print(if ok { "level_disagreement" } else { "level_no_source" }, "\tgem\t", key, "\t", encoded,
                      "\t", names[i], "\t", row, "\t", rule.col.name, "\t", level);
            }
        }
        if prior != passed + failed + missing { covered++; }
    }
    if topic == "mod" { print("description_summary\tchecked\t", counts.checked, "\tmatched\t", counts.lines); }
    if reverse {
        var excluded = 0; var absent = 0;
        for found, node in seen {
            if found { continue; }
            let alt = node >= tables[0].count;
            let row = if alt { node - tables[0].count } else { node };
            let source = tables[if alt { 3 } else { 0 }];
            let id, ok = source.text(row, source.column("Id")); if !ok { abort(topic); }
            if topic == "passive" {
                let name, read = source.text(row, source.column("Name")); if !read { abort(topic); }
                if id.len == 0 || profiling::excluded_passive(name) || (alt && profiling::excluded_alternate(id)) { excluded++; continue; }
            }
            absent++; print("missing_draft\t", if alt { "alternate" } else { topic }, "\t", id, "\t", row);
        }
        print("coverage_summary\t", topic, "\tsource_rows\t", seen.len, "\texcluded\t", excluded, "\tmissing_drafts\t", absent, "\textra_drafts\t", extra,
              "\tslots\t", counts.slots, "\tmatched_ids\t", counts.matched, "\tmissing_ids\t", counts.missing, "\twrong_ids\t", counts.wrong,
              "\textra_ids\t", counts.extra, "\tpresent_values\t", counts.present, "\tomitted_zeroes\t", counts.zeros, "\tmissing_values\t", counts.gaps, "\tpublic_without_text\t", counts.no_text);
    }
    if topic == "gem" {
        print("gem_stat_summary\tprimary_level_matches\t", gems.primary, "\tquality_matches\t", gems.quality, "\tgaps\t", gems.gaps, "\tvector_gaps\t", gems.vectors);
        print("unchecked_level_fields\t", skipped);
    }
    print("audit_summary\t", topic, "\tdrafts\t", drafts.ids.len, "\tcovered\t", covered, "\tmatched\t", passed, "\tdisagreed\t", failed, "\tno_source\t", missing);
}

fn main() {
    let a = args();
    if a.len != 7 || !source::valid_patch(a[1]) { abort("expected PATCH CLIENT ITEM MOD PASSIVE GEM"); }
    let build = source::client_build(a[2], a[1]); if build.failed { abort(build.text); }
    print("audit_build\t", a[1]);
    audit(a[1], a[2], "item", a[3], ["BaseItemTypes", "AttributeRequirements", "WeaponTypes", "ArmourTypes", "ShieldTypes", "Flasks"]);
    audit(a[1], a[2], "mod", a[4], ["Mods", "BuffTemplates", "KeywordPopups", "Stats"]);
    audit(a[1], a[2], "passive", a[5], ["PassiveSkills", "BuffTemplates", "BuffDefinitions", "AlternatePassiveSkills", "Stats"]);
    audit(a[1], a[2], "gem", a[6], ["BaseItemTypes", "SkillGems", "GrantedEffects", "GrantedEffectsPerLevel", "GrantedEffectStatSetsPerLevel", "ItemExperiencePerLevel", "GrantedEffectStatSets", "GrantedEffectQualityStats", "Stats", "ItemExperienceTypes"]);
}
