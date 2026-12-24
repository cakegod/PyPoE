namespace maintainer;
import game from "../game";
import formats from "../formats";
import source from "../source";
import std;
import dictionary;
import json;

const topology_tables = ["PassiveSkills", "PassiveSkillTrees", "Characters", "Ascendancy", "PassiveSkillVariantTypes", "ClassPassiveSkillOverrides", "AscendancyPassiveSkillOverrides", "PassiveSkillVariants"];
const topology_kinds = ["Passive", "PassiveTree", "Character", "Ascendancy", "PassiveVariantType", "ClassOverride", "AscendancyOverride", "PassiveVariant"];
fn topology_row(table: i64, row: i64) -> u8[>..] { return raw_lineage_row(topology_kinds, table, row); }
fn topology_position(tree: u8[:], id: u32) -> u8[>..] { return str("PassivePosition:", tree.len, ":", tree, "#", id); }
struct GraphRows { first: i32, last: i32, count: i64 }
// Source-local graph positions and owner/override rows, not inherited edges
// or a model of playable prerequisites.
fn with_passive_topology<F>(c: PassiveTopologyCapture, tables: PassiveTopologyInput[:], graphs: PassiveTopologyInput[:]) -> bool {
    if tables.len != topology_tables.len || graphs.len < 1 || graphs.len > 256 || !source::valid_patch(c.build) || !source::valid_sha256(c.layout_sha256) || c.layout_sha256 != game::layout_digest_for(2, c.build) { return false; }
    var total = 0; if !topology_inputs(tables, total) || !topology_inputs(graphs, total) { return false; }
    var manifest = str(topology_sources_header); var rows = str(topology_rows_header); var valid = true;
    var columns: game::Column[>..] = []; var ts: game::Table[>..] = []; var table_rows = 0;
    fn add_source(id: i64, kind: u8[:], input: PassiveTopologyInput) {
        format(manifest, id, "\t", kind, "\t", input.name, "\t", input.raw.len, "\t", input.sha256, "\t", c.build, "\t", c.layout_sha256, "\tdeclared_client_bytes\n");
    }
    for name, i in topology_tables {
        let at = topology_source_id(tables, name); if at < 0 { return false; }
        let input = tables[at]; let start = columns.len; columns.append(game::schema(2, c.build, name)); let table = game::open_dat(input.raw, columns[start..], 8);
        if table.width == 0 || table.count > 1000000 - table_rows { return false; } table_rows += table.count; ts.push(table); add_source(i, "DAT", input);
    }
    for input, i in graphs { add_source(topology_tables.len + i, "PSG", input); }
    fn emit(src: i64, at: u8[:], entity: u8[:], rel: u8[:], value: u8[:], detail: u8[:] = "", certainty: u8[:] = "raw") {
        if valid { valid = raw_lineage_emit(rows, src, at, entity, rel, value, detail, certainty); }
    }
    fn literal(src: i64, at: u8[:], entity: u8[:], rel: u8[:], value: u8[:], detail: u8[:] = "", certainty: u8[:] = "raw") { emit(src, at, entity, rel, str("=", value), detail, certainty); }
    for table, i in ts[..5] {
        let col = table.column("Id"); if col.encoding != "ref|string" { return false; }
        var names = str(""); var seen = dictionary<const u8[:], i64> {};
        for row in table.count {
            if !valid { return false; } let id, state = world_text(table, row, col); if state == WorldTextState.Invalid || id.len > 4096 || !topology_text(id, true) { return false; }
            let entity = topology_row(i, row); let at = str(row, "/Id");
            if state == WorldTextState.Null { literal(i, at, entity, "Id", "null", "null_identity", "unresolved"); continue; }
            if id.len == 0 { literal(i, at, entity, "Id", "", "anonymous_row", "unresolved"); continue; }
            emit(i, at, entity, "Id", str(topology_kinds[i], ":", id), "literal_id_not_uniqueness_claim");
            let prior = seen.get(id); if prior { emit(i, at, entity, "duplicate Id", topology_row(i, prior), "same_literal_identity", "unresolved"); }
            else { let off = names.len; names.append(id); seen.insert(names[off..], row); }
        }
    }
    let refs = [
        WorldReference { 0, "Characters", 2, "ref|list|ref|out" }, WorldReference { 0, "Ascendancy", 3, "ref|out" }, WorldReference { 0, "VisibleForAscendancy", 3, "ref|out" },
        WorldReference { 0, "UnlockedBy", 0, "ref|list|ref|generic" }, WorldReference { 0, "VariantType", 4, "ref|out" },
        WorldReference { 3, "Character", 2, "ref|out" }, WorldReference { 3, "BaseAscendancy", 3, "ref|generic" },
        WorldReference { 5, "CharacterToOverrideFor", 2, "ref|out" }, WorldReference { 5, "SkillToOverride", 0, "ref|out" }, WorldReference { 5, "Override", 0, "ref|out" },
        WorldReference { 6, "AscendancyToOverrideFor", 3, "ref|out" }, WorldReference { 6, "SkillToOverride", 0, "ref|out" }, WorldReference { 6, "Override", 0, "ref|out" },
        WorldReference { 7, "Type", 4, "ref|out" }, WorldReference { 7, "Variant", 0, "ref|out" }];
    for r in refs {
        let t = ts[r.from]; let col = t.column(r.key); if col.encoding != r.encoding || col.kind != game::Kind.Ref { return false; }
        for row in t.count {
            if !valid { return false; } let entity = topology_row(r.from, row); let at = str(row, "/", r.key);
            fn values(xs: game::Cells&) {
                if xs.kind != game::Kind.Ref { valid = false; return; }
                if xs.count == 0 { literal(r.from, at, entity, r.key, "[]", "empty_list"); return; }
                for i in xs.count { let loc = if col.many { str(at, "/", i) } else { copy(at) }; let v = xs.integer(i);
                    if xs.missing(i) { literal(r.from, loc, entity, r.key, "null", "null_ref"); }
                    else if v < 0 || v >= ts[r.to].count { literal(r.from, loc, entity, r.key, str(v), "out_of_range_ref", "unresolved"); }
                    else { emit(r.from, loc, entity, r.key, topology_row(r.to, v), "exact_raw_row_reference"); }
                }
            }
            if col.many { let xs, ok = t.list(row, col); if !ok { return false; } values(xs); } else { let xs = t.cells(row, col); if xs.count != 1 { return false; } values(xs); }
        }
    }
    let skills = ts[0]; let graph_id = skills.column("PassiveSkillGraphId"); if graph_id.encoding != "ushort" { return false; }
    var by_graph = dictionary<u32, GraphRows> {}; var next: i32[>..] = []; for i in skills.count { next.push(-1); }
    for row in skills.count {
        let cell = skills.cells(row, graph_id); if cell.count != 1 { return false; } let id = cell.integer(0) as u32;
        literal(0, str(row, "/PassiveSkillGraphId"), topology_row(0, row), "PassiveSkillGraphId", str(id));
        let hit = by_graph.get(id); if hit { next[hit.last] = row as i32; hit.last = row as i32; hit.count++; }
        else { by_graph.insert(id, GraphRows { row as i32, row as i32, 1 }); }
    }
    for field in ["IsNotable", "IsKeystone", "IsAscendancyStartingNode", "IsJewelSocket", "IsMultipleChoice", "IsMultipleChoiceOption", "IsFree", "IsAnointmentOnly", "IsProxyPassive"] {
        let col = skills.column(field); if col.encoding != "bool" { return false; }
        for row in skills.count { let xs = skills.cells(row, col); let n = xs.integer(0); if xs.count != 1 || n < 0 || n > 1 { return false; } literal(0, str(row, "/", field), topology_row(0, row), field, str(n)); }
    }
    let trees = ts[1]; let path = trees.column("PassiveSkillGraph"); if path.encoding != "ref|string" { return false; }
    var used: bool[256] = [false; 256];
    for row in trees.count {
        let value, state = world_text(trees, row, path); if state == WorldTextState.Invalid || value.len > 4096 || !topology_text(value, true) { return false; }
        let hit = topology_source_id(graphs, value); let entity = topology_row(1, row); let at = str(row, "/PassiveSkillGraph");
        if hit < 0 { literal(1, at, entity, "PassiveSkillGraph", value, "graph_capture_missing", "unresolved"); }
        else { used[hit] = true; emit(1, at, entity, "PassiveSkillGraph", str("PassiveGraph:", graphs[hit].name), "exact_source_path"); }
    }
    for input, i in graphs {
        if !used[i] || !valid { return false; } let src = topology_tables.len + i; let entity = str("PassiveGraph:", input.name);
        var warnings = str(""); var previous_group = -1; var ordinal = 0;
        fn group(g: i64, v: formats::PassiveGroup) {
            previous_group = g; ordinal = 0;
            let at = str("groups/", g); let e = str(entity, "/group/", g);
            emit(src, at, entity, "stored group", e);
            literal(src, str(at, "/x"), e, "x", str(v.x)); literal(src, str(at, "/y"), e, "y", str(v.y));
            literal(src, str(at, "/flag"), e, "flag", str(v.flag)); literal(src, str(at, "/node_count"), e, "node count", str(v.node_count));
        }
        let graph, error = formats::visit_passive_graph(input.raw, warnings, group) { g, node =>
            if g != previous_group { valid = false; }
            if valid {
                let at = str("groups/", g, "/nodes/", ordinal); ordinal++; let e = topology_position(input.name, node.skill);
                emit(src, at, entity, "stored node", e, "raw_position");
                literal(src, str(at, "/skill"), e, "skill", str(node.skill)); literal(src, str(at, "/radius"), e, "radius", str(node.radius)); literal(src, str(at, "/position"), e, "position", str(node.position));
                let hit = by_graph.get(node.skill);
                if !hit { literal(src, str(at, "/skill"), e, "DAT row match", str(node.skill), "no_exact_DAT_graph_id", "unresolved"); }
                else {
                    var r = hit.first;
                    for k in hit.count {
                        emit(src, str(at, "/skill"), e, "DAT row candidate", topology_row(0, r), if hit.count == 1 { "unique_raw_graph_id" } else { "ambiguous_raw_graph_id" }, if hit.count == 1 { "candidate" } else { "unresolved" });
                        r = next[r];
                    }
                }
                var j = 0; formats::psg_edges(node) { edge =>
                    let loc = str(at, "/edges/", j); j++;
                    emit(src, loc, e, "stored arc", topology_position(input.name, edge.target), str("spline=", edge.spline), "raw");
                };
            }
        };
        // The normal client parser skips corrupt oversized edge lists; a
        // source-bound sidecar refuses that loss instead of declaring absence.
        if error.len != 0 || warnings.len != 0 || !valid { return false; }
        literal(src, "header/major", entity, "major", str(graph.major)); literal(src, "header/minor", entity, "minor", str(graph.minor));
        for v, j in graph.orbits { literal(src, str("header/orbits/", j), entity, "orbit", str(v)); }
        var j = 0; formats::psg_roots(graph) { root => emit(src, str("roots/", j), entity, "stored root", topology_position(input.name, root), "raw_position"); j++; };
        let consumed = 3 + graph.orbits.len + 4 + graph.roots.len + 4 + graph.groups.len;
        if input.raw.len > consumed { literal(src, "trailing", entity, "trailing bytes", str(input.raw.len - consumed), "uninterpreted", "unresolved"); }
    }
    if !valid { return false; } F(manifest[..], rows[..]); return true;
}
