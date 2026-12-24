// English PoE 2 numbered patch drafts. No image or publishing dependencies.
import game from "../game";
import gems from "../gems";
import formats from "../formats";
import storage from "../storage";
import profiling from "../profiling";
import os;
import std;

struct Edge { tree: i64, target: i64 }
fn main() {
    let a = args(); if a.len != 4 { abort("passives PATCH ROOT OUTPUT"); }
    let root = a[2];
    let names = ["PassiveSkills", "AlternatePassiveSkills", "PassiveSkillTrees", "Stats", "Ascendancy", "AtlasPassiveSkillSubTrees", "SkillGems", "GemEffects", "GrantedEffects", "BuffTemplates", "BuffDefinitions", "AlternateTreeVersions", "KeywordPopups", "BaseItemTypes", "ClientStrings"];
    var paths: const u8[:][>..] = []; var backing = str("");
    fn add(path: u8[:]) { let start = backing.len; backing.append(path); paths.push(backing[start..]); }
    for name in names { if name == "ClientStrings" { add("Data/ClientStrings.dat64"); } else { add(str("Data/Balance/", name, ".datc64")); } }
    add(str("Data/StatDescriptions/passive_skill_stat_descriptions.csd"));
    add(str("Data/StatDescriptions/atlas_stat_descriptions.csd"));
    add("Data/StatDescriptions/passive_skill_variant_stat_descriptions.csd");
    add("Data/StatDescriptions/atlas_variant_stat_descriptions.csd");
    add("Data/Balance/ClientStrings.datc64");
    var index = storage::Index {};
    if !storage::index_data(root, paths, index) { abort(root); }
    var bytes: u8[>..] = []; var cols: game::Column[>..] = []; var t: game::Table[>..] = [];
    for name, i in names {
        let start = bytes.len; let col = cols.len;
        var raw = str(""); if !storage::load(root, paths[i], index, raw) && !(name == "ClientStrings" && storage::load(root, paths[paths.len-1], index, raw)) { abort(name); }
        bytes.append(raw); cols.append(game::schema(2, a[1], name));
        let table = game::open_dat(bytes[start..], cols[col..], 8);
        if table.width == 0 { abort(name); } t.push(table);
    }
    var book = game::Descriptions {}; var links = game::Links {}; var err = str("");
    links.init_links(false); links.keyword_terms(t[12]);
    let normal = read_stat_file(book, root, paths[names.len], "English", index, err);
    let atlas = read_stat_file(book, root, paths[names.len+1], "English", index, err);
    let variant = read_stat_file(book, root, paths[names.len+2], "English", index, err);
    let region = read_stat_file(book, root, paths[names.len+3], "English", index, err);
    var strings = game::RowIndex {}; if !strings.build(t[14], t[14].column("Id")) { abort("ClientStrings"); }
    if err.len > 0 { abort(err); }
    var edges: Edge[>..] = []; var owners: i64[>..] = [];
    var files: u8[][>..] = [];
    for row in t[2].count { files.push(str(gem_text(t[2], row, "PassiveSkillGraph"), ".psg")); }
    var trees = storage::Index {}; if !storage::index_data(root, files[..], trees) { abort(root); }
    for file, j in files {
        var raw = str(""); if !storage::load(root, file, trees, raw) { abort(file); }
        var warnings = str(""); var tree = profiling::Tree {}; var requested: u32[>..] = [];
        fn group(id: i64, data: formats::PassiveGroup) {}
        let graph, error = formats::visit_passive_graph(raw, warnings, group) { g, n =>
            let duplicate = tree.ids.contains(n.skill); let node = tree.node(n.skill); requested.push(n.skill);
            formats::psg_edges(n) { e => tree.connect(node, e.target, duplicate); };
        };
        if error.len != 0 || warnings.len != 0 { abort(file); } tree.complete();
        var mapping = game::PassiveRows {}; let issue = game::select_passive_rows(t[0], requested, mapping);
        if issue.len > 0 { abort(issue); }
        for row in t[0].count {
            for target in tree.connections(gem_int(t[0], row, "PassiveSkillGraphId") as u32) {
                let dest = mapping.passive_row(target); if dest < 0 { continue; }
                edges.push(Edge { j, dest }); owners.push(row);
            }
        }
    }
    var starts: i64[>..] = []; var order: i64[>..] = []; starts.resize(t[0].count+1, 0); order.resize(edges.len, 0);
    for row in owners { starts[row]++; }
    for j in 1..starts.len { starts[j] += starts[j-1]; }
    for j in edges.len { let k = edges.len-1-j; starts[owners[k]]--; order[starts[owners[k]]] = k; }
    var output = str("");
    fn field(key: u8[:], value: u8[:]) {
        if key != "stat_text" && value.len == 0 { return; }
        format(output, "|", key); for j in key.len..36 { output.push(' '); } format(output, "= ", value, "\n");
    }
    for which in 2 {
        let p = &t[which]; let alt = which == 1;
        for row in p.count {
            let id = gem_text(p, row, "Id"); let name = gem_text(p, row, "Name");
            if id.len == 0 || name.len == 0 || starts_with(name, "[DNT") || starts_with(name, "[UNUSED") { continue; }
            if alt && (any(["vaal_", "karui_", "maraketh_", "templar_", "eternal_"]) { starts_with(id, it) }) { continue; }
            if output.len > 0 { output.push('\n'); } output.append("{{Passive skill\n");
            field("id", id); field("name", links.keywords(name, false, true));
            var grant = str("");
            var flavour = str(""); var clean = str("");
            format_replaced(clean, gem_text(p, row, "FlavourText"), "\r", "");
            format_replaced(flavour, clean, "\n", "<br>");
            if find(flavour, "[DNT") < 0 && find(flavour, "[UNUSED") < 0 { field("flavour_text", flavour); }
            fn num(key: u8[:]) -> i64 { return gem_int(p, row, key); }
            if alt {
                field("alternate_tree", gem_text(t[11], gem_ref(p, row, "AlternateTreeVersion"), "ConquerorType"));
                field("random_stats_min", str(num("RandomMin"))); field("random_stats_max", str(num("RandomMax")));
                let sizes, ok = gem_list(p, row, "PassiveType"); if !ok { abort(id); }
                for j in sizes.count {
                    if sizes.integer(j) == 4 { field("is_keystone", "True"); }
                    if sizes.integer(j) == 3 { field("is_notable", "True"); }
                }
            } else {
                let ascend = gem_ref(p, row, "Ascendancy"); if ascend >= 0 { field("ascendancy_class", gem_text(t[4], ascend, "Name")); }
                let sub = gem_ref(p, row, "AtlasSubTree"); if sub >= 0 { field("atlas_sub_tree", gem_text(t[5], sub, "Id")); }
                let buffs, valid = gem_list(p, row, "PassiveSkillBuffs"); if !valid { abort(id); }
                var buff = str("");
                for j in buffs.count {
                    if j > 0 { buff.push(','); } buff.append(gem_text(t[10], gem_ref(t[9], buffs.integer(j), "BuffDefinition"), "Id"));
                }
                field("buff_id", buff);
                let skill = gem_ref(p, row, "GrantedSkill");
                if skill >= 0 {
                    let label = gem_text(t[13], gem_ref(t[6], skill, "BaseItemType"), "Name");
                    if label.len > 0 && !starts_with(label, "[DNT") && !starts_with(label, "[UNUSED") { format(grant, "Grants Skill: [[", label, "]]"); }
                    let effects, ok = gem_list(t[6], skill, "GemEffects"); if !ok { abort(id); }
                    if effects.count > 0 { field("granted_skill", gem_text(t[8], gem_ref(t[7], effects.integer(0), "GrantedEffect"), "Id")); }
                }
                for amount, k in [num("SkillPointsGranted"), num("WeaponPointsGranted")] {
                    if amount <= 0 { continue; }
                    let key = str("PassiveNodeGrants", if k == 0 { "Passive" } else { "Specialisation" }, if amount == 1 { "Point" } else { "Points" });
                    let template = gem_text(t[14], strings.lookup(key), "Text"); if template.len == 0 { abort(key); }
                    var message = str(""); format_replaced(message, template, "{0}", str(amount));
                    if grant.len > 0 { grant.append("<br>"); } grant.append(links.keywords(message, false));
                }
                if num("SkillPointsGranted") > 0 { field("skill_points", str(num("SkillPointsGranted"))); }
                if num("WeaponPointsGranted") > 0 { field("weapon_points_granted", str(num("WeaponPointsGranted"))); }
                let flags = ["is_keystone", "is_notable", "is_icon_only", "is_jewel_socket", "is_ascendancy_starting_node", "is_multiple_choice", "is_multiple_choice_option", "is_free"];
                for key, j in ["IsKeystone", "IsNotable", "IsJustIcon", "IsJewelSocket", "IsAscendancyStartingNode", "IsMultipleChoice", "IsMultipleChoiceOption", "IsFree"] {
                    if num(key) != 0 { field(flags[j], "True"); }
                }
                if num("SkillType") == 1 { field("is_atlas_passive", "True"); }
                if num("IsAttribute") != 0 { field("is_attribute", "True"); }
            }
            field("icon", game::passive_icon(gem_text(p, row, if alt { "DDSIcon" } else { "Icon_DDSFile" })));
            let slots, ok = gem_list(p, row, "Stats"); if !ok || slots.count > (if alt { 6 } else { 7 }) { abort(id); }
            var stats: game::Stat[>..] = []; var keys = str("");
            for i in slots.count {
                let at = keys.len; keys.append(gem_text(t[3], slots.integer(i), "Id")); let key = keys[at..];
                if key.len == 0 { abort(id); }
                let lo = num(str("Stat", i+1, if alt { "Min" } else { "Value" })); let hi = if alt { num(str("Stat", i+1,"Max")) } else { lo };
                field(str("stat", i+1, "_id"), key); field(str("stat", i+1, if alt { "_min" } else { "_value" }), str(lo));
                if alt { field(str("stat", i+1, "_max"), str(hi)); }
                stats.push(game::Stat { key, lo, hi });
            }
            var hits: i64[>..] = []; var lines = str("");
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
                let buffs, valid = gem_list(p, row, "PassiveSkillBuffs"); var n = slots.count;
                for j in buffs.count {
                    let buff = buffs.integer(j);
                    let ids, good = gem_list(t[10], gem_ref(t[9], buff, "BuffDefinition"), "Stats");
                    let values, read = gem_list(t[9], buff, "Buff_StatValues");
                    if !good || !read || ids.count != values.count { abort(id); }
                    for k in ids.count {
                        n++; field(str("stat", n, "_id"), gem_text(t[3], ids.integer(k), "Id"));
                        field(str("stat", n, "_value"), str(values.integer(k)));
                    }
                }
            }
            book.match_groups(file, stats, false, hits);
            for entry in hits {
                let line = gem_stat_line(book, entry, stats, err); if err.len > 0 { abort(err); }
                if line.len == 0 { continue; } if lines.len > 0 { lines.append("<br>"); } lines.append(line);
            }
            if grant.len > 0 && lines.len > 0 { grant.append("<br>"); }
            grant.append(links.keywords(lines, false));
            if !alt || grant.len > 0 { field("stat_text", grant); }
            if !alt {
                var first = str(""); var count = 0;
                var k = starts[row];
                while k < starts[row+1] {
                    let j = edges[order[k]].tree; var targets = str("");
                    while k < starts[row+1] && edges[order[k]].tree == j {
                        let dest = edges[order[k]].target; k++;
                        if targets.len > 0 { targets.push(','); } targets.append(gem_text(p, dest, "Id"));
                    }
                    if targets.len == 0 { continue; } count++;
                    field(str("tree", count, "_id"), gem_text(t[2], j, "Id")); field(str("tree", count, "_connections"), targets);
                    if count == 1 { first.append(targets); }
                }
                field("connections", first);
            }
            output.append("}}\n");
        }
    }
    if output.len == 0 || !write_file(a[3], output) { abort(a[3]); }
}
