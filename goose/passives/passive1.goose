import std;

// PoE 1 supports two fixed stat slots for timeless passives, five normal
// slots, and a separate Ruthless block. They are not PoE 2's gem stat slots.
fn passive1_batch(root: u8[:], build: u8[:], lang: u8[:], alt: bool, job: BatchPages&) {
    var none: const u8[:][>..] = [];
    let r = WikiRequest { "passive", 1, none[..], none[..], none[..], none[..], "", true };
    let rows = RowOptions { alternate: alt }; var out = Drafts { [], [] };
    passive1_export(root, build, lang, r, rows, false, out, job);
}

fn passive1_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, job: BatchPages? = null, art: Drafts? = null) {
    let alt = rows.alternate;
    var names: const u8[:][>..] = ["Stats", "ClientStrings"];
    if alt { names.append(["AlternatePassiveSkills", "AlternateTreeVersions"]); }
    else { names.append(["PassiveSkills", "PassiveSkillTrees", "ReminderText", "Ascendancy", "PassiveSkillMasteryGroups", "BuffTemplates", "BuffDefinitions", "Descendancy", "BrequelPassiveSubTrees"]); }
    var data = str(""); var cols: game::Column[>..] = []; var t: game::Table[>..] = [];
    wiki_tables(root, build, lang, 1, names, if alt { 4 } else { 9 }, data, cols, t);
    let p = &t[2];
    var paths: const u8[:][>..] = ["Metadata/StatDescriptions/passive_skill_stat_descriptions.csd", "Metadata/StatDescriptions/atlas_stat_descriptions.csd", "Metadata/StatDescriptions/passive_skill_aura_stat_descriptions.csd"];
    var book = game::Descriptions {}; var links = game::Links {}; var index = storage::Index {};
    var clients = game::RowIndex {}; var lookups = Quantifiers { root, build, lang, 1, index }; lookups.register(paths);
    if !storage::index_data(root, paths, index) { fail("Missing PoE 1 passive description index."); }
    if lang == "English" { links.init_links(true); } custom_descriptions(book, true, lang);
    let normal = load_csd(book, root, paths[0], lang, index);
    let atlas = load_csd(book, root, paths[1], lang, index);
    let aura = if alt { -1 } else { load_csd(book, root, paths[2], lang, index) };
    for name, i in names { lookups.tables.insert(name, t[i]); }
    let ctx = StatContext { true, book, links, t[1], clients, lookups };
    var edges: PassiveEdge[>..] = []; var starts: i64[>..] = []; var order: i64[>..] = [];
    if !alt {
        let _, graph, offsets, sorted, _ = passive_graph_index(root, p, t[3], false);
        edges.append(graph); starts.append(offsets); order.append(sorted);
    }
    var images = dictionary<const u8[:], const u8[:]> {};
    let selected = select_rows(p, r, rows, build);
    for row in selected {
        let id = text_at(p, row, "Id"); let name = text_at(p, row, "Name");
        if !alt {
            if id.len == 0 || name.len == 0 { if job { job.skipped++; } continue; }
            if starts_with(id, "royale") || starts_with(name, "[DNT") || starts_with(name, "[UNUSED") || integer_at(p, row, "IsProxyPassive") != 0 { continue; }
        }
        var invalid = false;
        var box = box("Passive skill", 27, lua, false);
        fn value(key: u8[:], v: u8[:]) { if v.len > 0 { box.put(key, v); } }
        fn num(col: u8[:]) -> i64 { return integer_at(p, row, col); }
        fn positive(col: u8[:], key: u8[:]) { let n = num(col); if n > 0 { box.put(key, n); } }
        fn flag(col: u8[:], key: u8[:]) { if num(col) != 0 { box.put(key, "True"); } }
        fn linked_field(col: u8[:], key: u8[:], target: i64, field: u8[:]) {
            let at = reference(p, row, col); if at >= 0 { value(key, text_at(t[target], at, field)); }
        }
        box.put("id", id); value("name", name);
        var clean = str(""); var flavour = str(""); format_replaced(clean, text_at(p, row, "FlavourText"), "\r", "");
        format_replaced(flavour, clean, "\n", "<br>"); value("flavour_text", flavour);
        let file = if starts_with(id, "atlas") { atlas } else { normal };
        if alt {
            linked_field("AlternateTreeVersionsKey", "alternate_tree", 3, "Id");
            positive("RandomMin", "random_stats_min"); positive("RandomMax", "random_stats_max");
            let kinds = list_at(p, row, "PassiveType"); var key = false; var notable = false;
            for k in kinds.count { let kind = kinds.integer(k); if kind == 4 && !key { box.put("is_keystone", "True"); key = true; } else if kind == 3 && !notable { box.put("is_notable", "True"); notable = true; } }
        } else {
            let reminders = list_at(p, row, "ReminderStrings"); var notes = str("");
            for j in reminders.count { if j > 0 { notes.append("<br>"); } notes.append(text_at(t[4], reminders.integer(j), "Text")); }
            value("reminder_text", notes);
            var ids = str(""); let buffs = list_at(p, row, "PassiveSkillBuffs");
            for i in buffs.count {
                let key = text_at(t[8], reference(t[7], buffs.integer(i), "BuffDefinitionsKey"), "Id");
                if key.len == 0 { invalid = true; break; }
                if i > 0 { ids.push(','); } ids.append(key);
            }
            if invalid { if job { job.skipped++; } continue; }
            value("buff_id", ids);
            positive("SkillPointsGranted", "skill_points"); linked_field("AscendancyKey", "ascendancy_class", 5, "Name");
            let keys = ["is_keystone", "is_notable", "is_multiple_choice_option", "is_multiple_choice", "is_icon_only", "is_jewel_socket", "is_ascendancy_starting_node", "is_anointment_only", "is_expansion"];
            for col, i in ["IsKeystone", "IsNotable", "IsMultipleChoiceOption", "IsMultipleChoice", "IsJustIcon", "IsJewelSocket", "IsAscendancyStartingNode", "IsAnointmentOnly", "IsExpansion"] { flag(col, keys[i]); }
            linked_field("MasteryGroup", "mastery", 6, "Id"); flag("HasHardmodeAlternate", "has_ruthless_alternate");
            value("name_ruthless", text_at(p, row, "NameHardmode")); positive("SkillPointsGrantedHardmode", "skill_points_ruthless");
            flag("IsAtlasWormhole", "is_atlas_wormhole"); linked_field("DescendancyKey", "descendancy_class", 9, "Name");
            linked_field("BrequelSubTree", "genesis_branch", 10, "Id"); flag("IsBrequelStartingNode", "is_genesis_starting_node"); flag("IsBrequelWomb", "is_genesis_womb");
            let kind = num("SkillType"); if kind == 1 { box.put("is_atlas_passive", "True"); } else if kind == 2 { box.put("is_genesis_passive", "True"); }
        }
        let icon = text_at(p, row, if alt { "DDSIcon" } else { "Icon_DDSFile" });
        let icon_name = game::passive_icon(icon); value("icon", icon_name);
        for version in (if alt { 1 } else { 2 }) {
            let suffix = if version == 0 { "" } else { "Hardmode" }; let prefix = if version == 0 { "" } else { "ruthless_" };
            let slots = list_at(p, row, if alt { "StatsKeys" } else if version == 0 { "Stats" } else { "StatsHardmode" });
            var statdata = str(""); var stats: game::Stat[>..] = []; var n = 0;
            for i in min(slots.count, if alt { 2 } else { 5 }) {
                let key = retain(statdata, text_at(t[0], slots.integer(i), "Id"));
                if key.len == 0 { invalid = true; break; }
                n++; let stem = str(prefix, "stat", n); let start = str("Stat", n);
                let lo = num(str(start, if alt { "Min" } else { "Value" }, suffix));
                let hi = if alt { num(str(start, "Max")) } else { lo };
                box.put(str(stem, "_id"), key); box.put(str(stem, if alt { "_min" } else { "_value" }), lo);
                if alt { box.put(str(stem, "_max"), hi); } if !passive1_stat(stats, game::Stat { key, lo, hi }) { invalid = true; break; }
            }
            if invalid { break; }
            var diagnostics = str(""); var text = ctx.stats_text(file, stats, false, diagnostics, []);
            if !alt {
                let buffs = list_at(p, row, if version == 0 { "PassiveSkillBuffs" } else { "BuffsHardmode" });
                for i in buffs.count {
                    let buff = buffs.integer(i); let def = reference(t[7], buff, "BuffDefinitionsKey");
                    let binary = list_at(t[8], def, if t[8].column("Binary_StatsKeys").size > 0 { "Binary_StatsKeys" } else { "GrantedFlags" }); let keys = if binary.count > 0 { binary } else { list_at(t[8], def, "StatsKeys") };
                    let values = list_at(t[7], buff, "Buff_StatValues"); if binary.count == 0 && keys.count != values.count { invalid = true; break; }
                    var effects: game::Stat[>..] = [];
                    for j in keys.count {
                        let key = retain(statdata, text_at(t[0], keys.integer(j), "Id")); let count = if binary.count > 0 { 1 } else { values.integer(j) };
                        n++; let stem = str(prefix, "stat", n); box.put(str(stem, "_id"), key); box.put(str(stem, "_value"), count);
                        if !passive1_stat(effects, game::Stat { key, count, count }) { invalid = true; break; }
                    }
                    if invalid { break; }
                    let line = ctx.stats_text(aura, effects[..], false, diagnostics, []);
                    let r = integer_at(t[7], buff, "AuraRadius");
                    if text.len > 0 { text.append("<br>"); }
                    if r != 0 { text.append(passive1_radius(line, r)); } else { text.append(line); }
                }
            }
            value(str(prefix, "stat_text"), text);
        }
        if invalid { if job { job.skipped++; } continue; }
        if !alt {
            var k = starts[row]; var n = 0; var first = str("");
            while k < starts[row + 1] {
                let tree = edges[order[k]].tree; var targets = str("");
                while k < starts[row + 1] && edges[order[k]].tree == tree {
                    if targets.len > 0 { targets.push(','); } targets.append(text_at(p, edges[order[k]].target, "Id")); k++;
                }
                n++; box.put(str("tree", n, "_id"), text_at(t[3], tree, "Id")); box.put(str("tree", n, "_connections"), targets);
                if n == 1 { first.append(targets); }
            }
            value("connections", first);
        }
        if art && icon_name.len > 0 { passive_artwork(art, images, icon_name, icon); }
        if job { box.close_box(); job.add_batch_page("Passive Skill:", id, box.body, "", false); }
        else { box.finish(out, "passive_skill", id); }
    }
}
// Infobox slots retain duplicates, but the translator receives one amount per
// stat ID. Disagreeing amounts invalidate this passive, not its entire family.
fn passive1_stat(stats: game::Stat[>..]&, value: game::Stat) -> bool {
    if value.id.len == 0 { return false; }
    for old in stats { if old.id == value.id { return old.low == value.low && old.high == value.high; } }
    stats.push(value); return true;
}

fn passive1_radius(text: u8[:], r: i64) -> u8[>..] {
    var result = str(""); var rest: const u8[:] = text;
    loop {
        let start = find(rest, "[[Nearby"); if start < 0 { result.append(rest); break; }
        result.append(rest[..start]); rest = rest[start..];
        let close = find(rest, "]]"); if close < 0 { result.append(rest); break; }
        let label = rest[8..close]; let display = if starts_with(label, "|") { label[1..] } else { label };
        format(result, "{{Radius|", display, "|", r / 10, ".", abs(r % 10), "m}}"); rest = rest[close + 2..];
    }
    return result;
}
