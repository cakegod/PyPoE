import passive1;
import std;
import dictionary;

struct PassiveEdge { tree: i64, target: i64 }

// Overrides and variants can occupy an existing node without owning its edges.
fn passive_replacements(t: game::Table[:], present: bool[:]) -> bool[>..] {
    var anchors: bool[>..] = []; anchors.resize(present.len, false);
    var result: bool[>..] = []; result.resize(present.len, false);
    var types = dictionary<i64, bool> {};
    for seen, row in present {
        if !seen || !area_visible(gem_text(t[0], row, "Name")) || gem_text(t[0], row, "Id").len == 0 { continue; }
        anchors[row] = true;
        let kind = gem_ref(t[0], row, "VariantType");
        if kind >= 0 { types.insert(kind, true); }
    }
    for owner, i in ["CharacterToOverrideFor", "AscendancyToOverrideFor"] {
        let table = &t[16+i]; let owners = &t[if i == 0 { 15 } else { 4 }];
        for row in table.count {
            let src = gem_ref(table, row, "SkillToOverride");
            let dest = gem_ref(table, row, "Override");
            let key = gem_ref(table, row, owner);
            if src < 0 || src >= anchors.len || !anchors[src] || dest < 0 || dest >= result.len { continue; }
            if key < 0 || key >= owners.count || gem_text(owners, key, "Id").len == 0 { continue; }
            if i == 1 && gem_int(owners, key, "Disabled") != 0 { continue; }
            result[dest] = true;
        }
    }
    for row in t[18].count {
        let dest = gem_ref(t[18], row, "Variant");
        if dest >= 0 && dest < result.len && types.contains(gem_ref(t[18], row, "Type")) { result[dest] = true; }
    }
    return result;
}

// The same PSG node can be shared by multiple passives. Build its stable
// per-row adjacency index once, including reverse edges and duplicate nodes.
fn passive_graph_index(root: u8[:], passives: game::Table&, graphs: game::Table&, allow_missing_league: bool) -> bool[>..], PassiveEdge[>..], i64[>..], i64[>..], bool {
    var present: bool[>..] = []; present.resize(passives.count, false);
    var genesis = false;
    var edges: PassiveEdge[>..] = []; var owners: i64[>..] = [];
    var files: u8[][>..] = [];
    for row in graphs.count { files.push(str(gem_text(graphs, row, "PassiveSkillGraph"), ".psg")); }
    var trees = storage::Index {}; if !storage::index_data(root, files[..], trees) { fail(root); }
    for file, j in files {
        var raw = str(""); if !storage::load(root, file, trees, raw) {
            if allow_missing_league && find(file, "LeagueSkillGraphs") >= 0 { continue; }
            fail(file);
        }
        var warnings = str(""); var tree = game::PassiveTree {}; var requested: u32[>..] = [];
        fn group(id: i64, data: formats::PassiveGroup) {}
        let graph, error = formats::visit_passive_graph(raw, warnings, group) { g, n =>
            let duplicate = tree.ids.contains(n.skill); let node = tree.node(n.skill); requested.push(n.skill);
            formats::psg_edges(n) { e => tree.connect(node, e.target, duplicate); };
        };
        if error.len != 0 || warnings.len != 0 { fail(file); } tree.complete();
        var mapping = game::PassiveRows {}; let issue = game::select_passive_rows(passives, requested, mapping);
        if issue.len > 0 { fail(issue); }
        if tree.rows.len > 0 && gem_text(graphs, j, "Id") == "BrequelTree" { genesis = true; }
        let graph_id = passives.column("PassiveSkillGraphId");
        for row in passives.count {
            let cell = passives.cells(row, graph_id); let key = cell.integer(0) as u32;
            if !tree.ids.contains(key) { continue; }
            present[row] = true;
            for target in tree.connections(key) {
                let dest = mapping.passive_row(target); if dest < 0 { continue; }
                edges.push(PassiveEdge { j, dest }); owners.push(row);
            }
        }
    }
    var starts: i64[>..] = []; var order: i64[>..] = []; starts.resize(passives.count+1, 0); order.resize(edges.len, 0);
    for row in owners { starts[row]++; }
    for j in 1..starts.len { starts[j] += starts[j-1]; }
    for j in edges.len { let k = edges.len-1-j; starts[owners[k]]--; order[starts[owners[k]]] = k; }
    return present, edges, starts, order, genesis;
}

fn passive_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, stream: bool = false, job: BatchPages? = null, art: Drafts? = null) {
    var images = dictionary<const u8[:], const u8[:]> {};
    let names = ["PassiveSkills", "AlternatePassiveSkills", "PassiveSkillTrees", "Stats", "Ascendancy", "AtlasPassiveSkillSubTrees", "SkillGems", "GemEffects", "GrantedEffects", "BuffTemplates", "BuffDefinitions", "AlternateTreeVersions", "KeywordPopups", "BaseItemTypes", "ClientStrings", "Characters", "ClassPassiveSkillOverrides", "AscendancyPassiveSkillOverrides", "PassiveSkillVariants"];
    var bytes: u8[>..] = []; var cols: game::Column[>..] = []; var t: game::Table[>..] = [];
    if rows.alternate {
        // Timeless passives have no regular nodes, edges, buffs, or skills.
        // Keep the shared projection's table slots, but only load its inputs.
        let slots = [1, 3, 11, 12, 14];
        var required: const u8[:][>..] = [];
        for slot in slots { required.push(names[slot]); }
        var loaded: game::Table[>..] = [];
        wiki_tables(root, build, lang, 2, required, required.len, bytes, cols, loaded);
        t.resize(names.len, game::Table { "", cols[..0], 8, 0, 0, 0 });
        for slot, i in slots { t[slot] = loaded[i]; }
    } else { wiki_tables(root, build, lang, 2, names, 16, bytes, cols, t); }
    let paths = ["Data/StatDescriptions/passive_skill_stat_descriptions.csd", "Data/StatDescriptions/atlas_stat_descriptions.csd", "Data/StatDescriptions/passive_skill_variant_stat_descriptions.csd", "Data/StatDescriptions/atlas_variant_stat_descriptions.csd", "Data/StatDescriptions/passive_skill_aura_stat_descriptions.csd"];
    var index = storage::Index {};
    if !storage::index_data(root, paths[..if rows.alternate { 1 } else { paths.len }], index) { fail("Cannot read passive descriptions."); }
    var book = game::Descriptions {}; var links = game::Links {};
    links.init_links(false); links.keyword_terms(t[12]);
    let normal = load_csd(book, root, paths[0], lang, index);
    fn regular_description(i: i64) -> i64 {
        return if rows.alternate { -1 } else { load_csd(book, root, paths[i], lang, index) };
    }
    let atlas = regular_description(1); let variant = regular_description(2);
    let region = regular_description(3); let aura = regular_description(4);
    var strings = game::RowIndex {};
    var lookups = Quantifiers { root, build, lang, 2, index };
    var ctx = StatContext { false, book, links, t[14], strings, lookups };
    fn regular_graph() -> bool[>..], PassiveEdge[>..], i64[>..], i64[>..], bool {
        if rows.alternate { return [], [], [], [], false; }
        return passive_graph_index(root, t[0], t[2], true);
    }
    let present, edges, starts, order, genesis = regular_graph();
    let replacements = passive_replacements(t[..], present[..]);
    for which in 2 {
        let p = &t[which]; let alt = which == 1;
        if alt != rows.alternate && !(alt && r.every) { continue; }
        let selected = select_rows(p, r, rows, build);
        for row in selected {
            let id = gem_text(p, row, "Id"); let name = gem_text(p, row, "Name");
            if id.len == 0 || name.len == 0 {
                if job { job.skipped++; } else if stream { draft_record(row, if id.len > 0 { id } else { "?" }, "", "Missing passive ID or name"); }
                continue;
            }
            if starts_with(name, "[DNT") || starts_with(name, "[UNUSED") { continue; }
            if alt && (any(["vaal_", "karui_", "maraketh_", "templar_", "eternal_"]) { starts_with(id, it) }) { continue; }
            var b = box("Passive skill", 35, lua, false);
            var issues = str("");
            var structural = false;
            fn field(key: u8[:], value: u8[:]) {
                if key == "stat_text" || value.len > 0 { b.put(key, value); }
            }
            field("id", id); field("name", links.keywords(name, false, true));
            var grant = str("");
            var flavour = str(""); var clean = str("");
            format_replaced(clean, gem_text(p, row, "FlavourText"), "\r", "");
            format_replaced(flavour, clean, "\n", "<br>");
            let unfinished = find(flavour, "[DNT") >= 0 || find(flavour, "[UNUSED") >= 0;
            if !unfinished { field("flavour_text", flavour); }
            fn num(key: u8[:]) -> i64 { return gem_int(p, row, key); }
            let icon = gem_text(p, row, if alt { "DDSIcon" } else { "Icon_DDSFile" });
            if alt {
                field("alternate_tree", gem_text(t[11], gem_ref(p, row, "AlternateTreeVersion"), "ConquerorType"));
                field("random_stats_min", str(num("RandomMin"))); field("random_stats_max", str(num("RandomMax")));
                if num("RandomMin") < 0 || num("RandomMax") < 0 { add_issue(issues, "Review nonstandard random_stats counts"); }
                else if num("RandomMin") > num("RandomMax") { add_issue(issues, "Review random_stats range before replacing it"); }
                let sizes, ok = gem_list(p, row, "PassiveType"); if !ok { fail(id); }
                for j in sizes.count {
                    if sizes.integer(j) == 4 { field("is_keystone", "True"); }
                    if sizes.integer(j) == 3 { field("is_notable", "True"); }
                }
            } else {
                let ascend = gem_ref(p, row, "Ascendancy"); if ascend >= 0 {
                    let label = gem_text(t[4], ascend, "Name");
                    if !area_visible(label) { add_issue(issues, "The passive belongs to an unnamed or disabled ascendancy"); }
                    field("ascendancy_class", label);
                }
                if icon.len == 0 { add_issue(issues, "No passive icon in the client"); }
                let sub = gem_ref(p, row, "AtlasSubTree"); if sub >= 0 { field("atlas_sub_tree", gem_text(t[5], sub, "Id")); }
                let buffs, valid = gem_list(p, row, "PassiveSkillBuffs"); if !valid { fail(id); }
                var buff = str("");
                for j in buffs.count {
                    if j > 0 { buff.push(','); } buff.append(gem_text(t[10], gem_ref(t[9], buffs.integer(j), "BuffDefinition"), "Id"));
                }
                field("buff_id", buff);
                let skill = gem_ref(p, row, "GrantedSkill");
                if skill >= 0 {
                    let label = gem_text(t[13], gem_ref(t[6], skill, "BaseItemType"), "Name");
                    if area_visible(label) { format(grant, "Grants Skill: [[", label, "]]"); }
                    else { add_issue(issues, "Granted skill has no visible client name"); }
                    let effects, ok = gem_list(t[6], skill, "GemEffects"); if !ok { fail(id); }
                    if effects.count > 0 { field("granted_skill", gem_text(t[8], gem_ref(t[7], effects.integer(0), "GrantedEffect"), "Id")); }
                }
                for amount, k in [num("SkillPointsGranted"), num("WeaponPointsGranted")] {
                    if amount <= 0 { continue; }
                    let key = str("PassiveNodeGrants", if k == 0 { "Passive" } else { "Specialisation" }, if amount == 1 { "Point" } else { "Points" });
                    let template = ctx.client_text(key); if template.len == 0 { fail(key); }
                    var message = str(""); format_replaced(message, template, "{0}", str(amount));
                    if grant.len > 0 { grant.append("<br>"); } grant.append(links.keywords(message, false));
                }
                if num("SkillPointsGranted") > 0 { field("skill_points", str(num("SkillPointsGranted"))); }
                if num("WeaponPointsGranted") > 0 { field("weapon_points_granted", str(num("WeaponPointsGranted"))); }
                let flags = ["is_keystone", "is_notable", "is_icon_only", "is_jewel_socket", "is_ascendancy_starting_node", "is_multiple_choice", "is_multiple_choice_option", "is_free"];
                for key, j in ["IsKeystone", "IsNotable", "IsJustIcon", "IsJewelSocket", "IsAscendancyStartingNode", "IsMultipleChoice", "IsMultipleChoiceOption", "IsFree"] {
                    if num(key) != 0 { field(flags[j], "True"); if j >= 2 { structural = true; } }
                }
                if num("SkillType") == 1 { field("is_atlas_passive", "True"); }
                if num("IsAttribute") != 0 { field("is_attribute", "True"); }
            }
            let icon_name = game::passive_icon(icon); field("icon", icon_name);
            if art && icon_name.len > 0 { passive_artwork(art, images, icon_name, icon); }
            let slots, ok = gem_list(p, row, "Stats"); if !ok || slots.count > (if alt { 6 } else { 7 }) { fail(id); }
            var stats: game::Stat[>..] = []; var keys = str("");
            for i in slots.count {
                let at = keys.len; keys.append(gem_text(t[3], slots.integer(i), "Id")); let key = keys[at..];
                if key.len == 0 { fail(id); }
                let lo = num(str("Stat", i+1, if alt { "Min" } else { "Value" })); let hi = if alt { num(str("Stat", i+1,"Max")) } else { lo };
                field(str("stat", i+1, "_id"), key); field(str("stat", i+1, if alt { "_min" } else { "_value" }), str(lo));
                if alt { field(str("stat", i+1, "_max"), str(hi)); }
                stats.push(game::Stat { key, lo, hi });
            }
            if !alt {
                for i in slots.count..7 {
                    let key = str("Stat", i+1, "Value"); let value = num(key);
                    if value != 0 { add_issue(issues, str(key, " is ", value, " but has no stat ID")); }
                }
            }
            let map = !alt && num("SkillType") == 1;
            let base = if map { atlas } else { normal }; let extra = if map { region } else { variant };
            var file = base;
            if !alt {
                for stat in stats {
                    var found: i64[>..] = [];
                    if !book.merged_lookup(base, stat.id, false, found) && found.len == 0 {
                        book.merged_lookup(extra, stat.id, false, found);
                        if found.len > 0 { file = extra; break; }
                    }
                }
            }
            let lines = ctx.stats_text(file, stats, false, issues, []);
            append_stat(grant, lines);
            if !alt {
                let buffs, valid = gem_list(p, row, "PassiveSkillBuffs"); var n = slots.count;
                for j in buffs.count {
                    let buff = buffs.integer(j);
                    let ids, good = gem_list(t[10], gem_ref(t[9], buff, "BuffDefinition"), "Stats");
                    let values, read = gem_list(t[9], buff, "Buff_StatValues");
                    if !good || !read || ids.count != values.count { fail(id); }
                    var effects: game::Stat[>..] = [];
                    for k in ids.count {
                        let key = retain(keys, gem_text(t[3], ids.integer(k), "Id"));
                        let amount = values.integer(k);
                        n++; field(str("stat", n, "_id"), key);
                        field(str("stat", n, "_value"), str(amount));
                        effects.push(game::Stat { key, amount, amount });
                    }
                    append_stat(grant, ctx.stats_text(aura, effects[..], false, issues, []));
                }
            }
            if !alt || grant.len > 0 { field("stat_text", grant); }
            if !alt {
                if !present[row] && !replacements[row] { add_issue(issues, "Passive is absent from all available client graphs"); }
                var hidden: const u8[:][>..] = []; var store = str("");
                var first = str(""); var count = 0;
                var k = starts[row];
                while k < starts[row+1] {
                    let j = edges[order[k]].tree; var targets = str("");
                    while k < starts[row+1] && edges[order[k]].tree == j {
                        let dest = edges[order[k]].target; k++;
                        if targets.len > 0 { targets.push(','); } let target = gem_text(p, dest, "Id"); targets.append(target);
                        if !area_visible(gem_text(p, dest, "Name")) && !contains_id(hidden, target) { hidden.push(retain(store, target)); }
                    }
                    if targets.len == 0 { continue; } count++;
                    field(str("tree", count, "_id"), gem_text(t[2], j, "Id")); field(str("tree", count, "_connections"), targets);
                    if count == 1 { first.append(targets); }
                }
                field("connections", first);
                if hidden.len > 0 {
                    sort(hidden) { a, b => compare(a, b) < 0 };
                    var names = str(""); for value in hidden { comma(names, value); }
                    add_issue(issues, str("Linked to hidden passive ", names));
                }
                if num("SkillType") == 2 && !genesis { add_issue(issues, "Missing Genesis tree graph"); }
            }
            if unfinished { add_issue(issues, "Client marks passive flavour_text as unfinished or unused"); }
            if !structural && grant.len == 0 { add_issue(issues, "No passive description in the client"); }
            if job { b.close_box(); job.add_batch_page("Passive Skill:", id, b.body, issues, false); } else if stream {
                b.close_box();
                draft_record(row, id, b.body, issues);
            } else { b.finish(out, "passive_skill", id, issues); }
        }
    }
    if art { passive_artwork_4k(root, art); }
}

// Reused icons are emitted once. Two different source textures that would
// overwrite each other are ambiguous, not a license to pick the first one.
fn passive_artwork(art: Drafts&, seen: dictionary<const u8[:], const u8[:]>&, stem: u8[:], path: u8[:]) {
    let name = str(stem, " passive skill icon.dds");
    let existing = seen.get(name[..]);
    if existing {
        if existing != path { fail(str("Different passive artwork maps to ", name)); }
        return;
    }
    page(art, name, path);
    let next = art.pages[art.pages.len - 1];
    seen.insert(next.label, next.body);
}

// PoE 2's icon exporter prefers the 4k sibling only when it exists in the
// requested client. Missing bundle bytes are an error, not a lower-res choice.
fn passive_artwork_4k(root: u8[:], art: Drafts&) {
    if art.pages.len == 0 { return; }
    var paths: u8[][>..] = [];
    for image in art.pages {
        let i = slash_after(image.body);
        paths.push(str(image.body[..i], "4k/", image.body[i..]));
    }
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index) { fail("Cannot read passive artwork index."); }
    let archive = str(root, "/Content.ggpk");
    let ggpk = file_exists(archive);
    for candidate, i in paths {
        let hit = index.entries.get(storage::key(candidate, index.seed));
        if (hit && hit.bundle >= 0) || file_exists(str(root, "/", candidate)) || (ggpk && storage::archive_file(archive, candidate).size > 0) {
            art.pages[i].body = retain(art.text, candidate);
        }
    }
}
