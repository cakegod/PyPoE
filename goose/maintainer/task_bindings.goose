namespace maintainer;
import .identity_join;
import .identity_sources;
import .table_review;
import .derive_graph;
import .cargo_observed;
import .official_tree;
import std;
import json;
import dictionary;
import source;
import profiling;

// Adapter joins are deliberately exact and source-local. Cargo rows are
// positive observations; graph-derived labels are declared review candidates.
// A duplicate identity or ambiguous path is held, never chosen by name.
struct TaskCargoColumn { column: const u8[:], field: const u8[:] }
struct TaskCargoRow { key: const u8[:], connections: const u8[:], root_value: const u8[:], record: const u8[:], root_known: bool, edges_known: bool }
struct TaskGraphColumn { column: const u8[:], mode: const u8[:], render: const u8[:], empty: const u8[:] = "" }
root struct TaskBindings {
    arena:           u8[>..]     = [], cells: TableResolvedCell[>..] = [], cargo_rows: TaskCargoRow[>..] = [],
    cargo_scope:     const u8[:] = "", cargo_kind: const u8[:] = "", cargo_sha256: const u8[:] = "",
    cargo_root_true: const u8[:] = "", cargo_root_false: const u8[:] = "", cargo_root_field: const u8[:] = "", cargo_edge_field: const u8[:] = "",
    cargo_null:      i64         = 0, cargo_total: i64 = 0, graph_report: u8[>..] = [],
}
fn task_binding_text(b: TaskBindings&, v: u8[:]) -> const u8[:] {
    let at = b.arena.len; b.arena.append(v); return b.arena[at..];
}
fn task_binding_cell(b: TaskBindings&, key: u8[:], column: u8[:], value: u8[:], artifact: u8[:], sha: u8[:], record: u8[:], locator: u8[:], held: bool, observed: bool, compare_mode: u8[:] = "bytes", hold_reason: u8[:] = "") -> bool {
    if b.cells.len >= table_review_max_cells || value.len > 65536 || b.arena.len > 128 * 1024 * 1024 - 8192 - value.len - locator.len - key.len - column.len - record.len - artifact.len ||
       !identity_key_valid(key) || !identity_text(column) || !source::valid_utf8(value) || !identity_text(artifact) || !source::valid_sha256(sha) || !identity_text(record) || !identity_text(locator) { return false; }
    b.cells.push(TableResolvedCell { task_binding_text(b, key), task_binding_text(b, column), task_binding_text(b, value), task_binding_text(b, artifact), task_binding_text(b, sha), task_binding_text(b, record), task_binding_text(b, locator), held, observed, task_binding_text(b, compare_mode), task_binding_text(b, hold_reason) }); return true;
}
fn task_cargo_column(tables: CargoAlias[:], columns: CargoColumn[:], field: u8[:]) -> i64 {
    let owner, name = cargo_qualified(tables, field); if owner < 0 { return -1; }
    var found = -1; for c, i in columns { if c.owner == owner && c.field == name { if found >= 0 { return -1; } found = i; } } return found;
}
fn task_cargo_text(v: CargoValue, arena: u8[:]) -> u8[>..] {
    return match v.kind { Text => str(arena[v.at..v.at + v.len]), Integer => str(v.number), True => str("true"), False => str("false"), Null => str("") };
}
fn task_bind_cargo(b: TaskBindings&, ix: IdentityIndex&, scope: u8[:], artifact: u8[:], capture: CargoCapture, request: u8[:], response: u8[:], kind: u8[:], key_field: u8[:], bindings: TaskCargoColumn[:], edge_field: u8[:] = "", root_field: u8[:] = "", root_true: u8[:] = "", root_false: u8[:] = "") -> bool {
    if b.cargo_scope.len > 0 || !identity_cargo(ix, scope, artifact, request, response, capture, key_field, kind) || bindings.len > 128 ||
       (root_field.len > 0) != (root_true.len > 0) || (root_field.len > 0) != (root_false.len > 0) || (root_true.len > 0 && (!identity_text(root_true) || !identity_text(root_false) || root_true == root_false)) { return false; }
    var ns:     json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(request, ns, decoded);
    var tables: CargoAlias[>..] = []; var columns: CargoColumn[>..] = []; var joins: CargoJoin[>..] = [];
    let limit = cargo_request(root, tables, columns, joins); let key = task_cargo_column(tables, columns, key_field);
    let edge = if edge_field.len > 0 { task_cargo_column(tables, columns, edge_field) } else { -1 };
    let flag = if root_field.len > 0 { task_cargo_column(tables, columns, root_field) } else { -1 };
    if limit < 0 || key < 0 || (edge_field.len > 0 && (edge < 0 || columns[edge].owner != columns[key].owner)) || (root_field.len > 0 && (flag < 0 || columns[flag].owner != columns[key].owner)) { return false; }
    var selected: i32[>..] = []; var seen = dictionary<const u8[:], bool> {};
    for binding in bindings {
        let at = task_cargo_column(tables, columns, binding.field);
        if at < 0 || !identity_text(binding.column) || !seen.insert(binding.column, true) { return false; }
        selected.push(at as i32);
    }
    b.cargo_scope = task_binding_text(b, scope); b.cargo_kind = task_binding_text(b, kind); b.cargo_sha256 = task_binding_text(b, capture.response_sha256);
    b.cargo_root_true = task_binding_text(b, root_true); b.cargo_root_false = task_binding_text(b, root_false); b.cargo_root_field = task_binding_text(b, root_field); b.cargo_edge_field = task_binding_text(b, edge_field);
    fn consume(ordinal: i64, values: CargoValue[:], arena: u8[:], pids: i64[:]) -> bool {
        let id = task_cargo_text(values[key], arena); if values[key].kind == CargoValueKind.Null || id.len == 0 { b.cargo_null++; return true; }
        let typed = str(kind, ":", id); let record = str("CargoRow:", ordinal);
        let claim = ix.identity_lookup(scope, typed);
        if claim.status != IdentityStatus.Unique && claim.status != IdentityStatus.Ambiguous { return false; }
        let edges = if edge >= 0 { task_cargo_text(values[edge], arena) } else { str("") }; let root_value = if flag >= 0 { task_cargo_text(values[flag], arena) } else { str("") };
        b.cargo_rows.push(TaskCargoRow { task_binding_text(b, typed), task_binding_text(b, edges), task_binding_text(b, root_value), task_binding_text(b, record), flag >= 0 && (root_value == root_true || root_value == root_false), edge >= 0 && values[edge].kind == CargoValueKind.Text });
        for binding, i in bindings {
            let at = selected[i]; let val = task_cargo_text(values[at], arena); let loc = str("cargoquery/", ordinal, "/title/", columns[at].label, "/request/", capture.request_sha256);
            if !task_binding_cell(b, typed, binding.column, val, artifact, capture.response_sha256, record, loc, values[at].kind == CargoValueKind.Null, true, "bytes", if values[at].kind == CargoValueKind.Null { "null_cargo_observation" } else { "" }) { return false; }
        }
        return true;
    }
    let parsed, total, warned, continued = cargo_capture_rows(response, tables, columns, limit, joins, consume);
    b.cargo_total = total; return parsed && !warned && !continued;
}
struct TaskGraphNode { key: const u8[:] = "", label: const u8[:] = "", locator: const u8[:] = "", unique: bool = false, label_seen: bool = false }
struct TaskGraphLabel { label: const u8[:], locator: const u8[:], duplicate: bool = false }
fn task_graph_pair(src: i32, dst: i32, mode: DeriveMode) -> i64 { return if mode == DeriveMode.Undirected { (min(src, dst) as i64) * 1000000 + max(src, dst) } else { (src as i64) * 1000000 + dst }; }
fn task_graph_compare(b: TaskBindings&, ix: IdentityIndex&, g: DeriveGraph&, selection: DerivedLineage&, nodes: TaskGraphNode[:], paths: DerivedPaths&, scope: u8[:], artifact: u8[:], sha: u8[:], revision: u8[:], selector: DeriveLineageSelector) -> bool {
    var ids = dictionary<const u8[:], i32> {}; var official = dictionary<i64, bool> {}; var cargo = dictionary<i64, bool> {};
    var overlap = 0; var only_cargo = 0; var ambiguous = 0; var unknown_root = 0; var root_not_observed = 0; var boundary = 0; var conflicts = 0; var matched_roots = str("");
    for n, i in nodes { if n.unique { if !ids.insert(n.key, i as i32) { return false; } } }
    for a in g.arcs { official.insert(task_graph_pair(a.src, a.dst, g.mode), true); }
    var row_ids = dictionary<const u8[:], bool> {}; var known_edges = dictionary<i32, bool> {}; let compare_edges = b.cargo_edge_field.len > 0 && g.mode == DeriveMode.Undirected;
    for row in b.cargo_rows {
        let claim = ix.identity_lookup(b.cargo_scope, row.key);
        if claim.status != IdentityStatus.Unique { ambiguous++; continue; }
        if !row_ids.insert(row.key, true) { return false; }
        let here = ids.get(row.key); if !here { only_cargo++; continue; } overlap++;
        let official_root = selection.nodes[here].root.len > 0;
        if b.cargo_root_field.len > 0 {
            if !row.root_known { unknown_root++; }
            else if (official_root && row.root_value == b.cargo_root_false) || (!official_root && row.root_value == b.cargo_root_true) {
                if conflicts >= 1000 { return false; }
                if conflicts > 0 { matched_roots.push(','); } conflicts++;
                matched_roots.append("{\"key\":"); json::format_string(matched_roots, row.key);
                context_field(matched_roots, "cargo_record", row.record); context_field(matched_roots, "cargo_value", row.root_value);
                context_field(matched_roots, "official_record", selection.nodes[here].entity); format(matched_roots, ",\"official_root\":", if official_root { "true" } else { "null" }); context_field(matched_roots, "status", if official_root { "positive_marker_conflicts_with_observed_cargo_false" } else { "cargo_positive_marker_not_observed_in_selected_official_scope" });
                let witness = if official_root { selection.nodes[here].root } else { selection.nodes[here].member };
                context_field(matched_roots, "official_locator", split(witness, '\t')[1]); matched_roots.push('}');
            } else if !official_root { root_not_observed++; }
        }
        if compare_edges && row.edges_known {
            known_edges.insert(here, true);
            for id in split(row.connections, ',') {
                let clean = trim(id); if clean.len == 0 { continue; }
                let dst = ids.get(str(b.cargo_kind, ":", clean)); if !dst { boundary++; continue; }
                cargo.insert(task_graph_pair(here, dst, g.mode), true);
            }
        }
    }
    var cargo_only = 0; var official_only = 0; var incomparable = 0;
    if compare_edges {
        official.each() { k, v => let a = (k / 1000000) as i32; let d = (k % 1000000) as i32; if cargo.contains(k) {} else if known_edges.contains(a) && known_edges.contains(d) { official_only++; } else { incomparable++; } };
        cargo.each() { k, v => if !official.contains(k) { cargo_only++; } };
    } else { incomparable = official.count; }
    b.graph_report.append("{\"policy\":\"rooted_source_topology_review_only\",\"scope\":"); json::format_string(b.graph_report, scope);
    context_field(b.graph_report, "artifact", artifact); context_field(b.graph_report, "sha256", sha); context_field(b.graph_report, "official_revision", revision); context_field(b.graph_report, "cargo_sha256", b.cargo_sha256);
    format(b.graph_report, ",\"selector\":{\"source\":", selector.source); context_field(b.graph_report, "kind", selector.kind); context_field(b.graph_report, "edge", selector.edge); context_field(b.graph_report, "mode", if selector.mode == DeriveMode.Undirected { "undirected" } else { "directed" }); format(b.graph_report, ",\"reverse\":", if selector.reverse { "true" } else { "false" });
    fn predicate(name: u8[:], p: LineagePredicate) { b.graph_report.push(','); json::format_key(b.graph_report, name); b.graph_report.append("{\"relation\":"); json::format_string(b.graph_report, p.relation); context_field(b.graph_report, "value", p.value); b.graph_report.push('}'); }
    predicate("membership", selector.membership); predicate("root", selector.root); predicate("mark", selector.mark); b.graph_report.push('}');
    format(b.graph_report, ",\"nodes\":", nodes.len, ",\"unique_identities\":", ids.count, ",\"roots\":", selection.roots.len, ",\"reached\":", paths.order.len,
       ",\"cyclic\":", if derive_cycle(g, paths) { "true" } else { "false" }, ",\"official_edges\":", official.count, ",\"official_boundary_edges\":", selection.boundary_edges,
       ",\"unresolved_edges\":", selection.unresolved_edge, ",\"unresolved_membership\":", selection.unresolved_member, ",\"unresolved_roots\":", selection.unresolved_root, ",\"unresolved_marks\":", selection.unresolved_mark,
       ",\"cargo_compared\":", if b.cargo_scope.len > 0 { "true" } else { "false" }, ",\"cargo_rows\":", b.cargo_total, ",\"cargo_null_keys\":", b.cargo_null, ",\"cargo_ambiguous_rows\":", ambiguous, ",\"identity_overlap\":", overlap, ",\"cargo_outside_selected\":", only_cargo,
       ",\"selected_without_unique_cargo_row\":", nodes.len - overlap, ",\"cargo_edges\":", cargo.count, ",\"cargo_boundary_edges\":", boundary,
       ",\"official_edges_not_observed_in_both_known_cargo_rows\":", official_only, ",\"official_edges_not_comparable\":", incomparable, ",\"cargo_edges_not_observed_in_selected_official_graph\":", cargo_only, ",\"cargo_root_unknown\":", unknown_root, ",\"official_root_predicate_not_observed\":", root_not_observed, ",\"edge_comparison\":"); json::format_string(b.graph_report, if compare_edges { "observed_undirected_pairs_only" } else { "not_comparable_without_undirected_contract" }); b.graph_report.append(",\"root_disagreements\":["); b.graph_report.append(matched_roots); b.graph_report.append("]}"); return b.graph_report.len <= 4 * 1024 * 1024;
}
fn task_bind_official(b: TaskBindings&, ix: IdentityIndex&, scope: u8[:], artifact: u8[:], capture: OfficialTreeCapture, raw: u8[:], kind: u8[:], selector: DeriveLineageSelector, label_relation: u8[:], columns: TaskGraphColumn[:]) -> bool {
    if b.graph_report.len > 0 || !identity_kind_valid(kind) || selector.kind != "TreeNode:" || !identity_text(label_relation) || columns.len == 0 || columns.len > 32 { return false; }
    var col_names = dictionary<const u8[:], bool> {}; for col in columns { if !identity_text(col.column) || !contains(["predecessor", "nearest_mark"], col.mode) || !contains(["literal", "link_label"], col.render) || !source::valid_utf8(col.empty) || col.empty.len > 256 || !col_names.insert(col.column, true) { return false; } }
    let src = ix.identity_source(scope, artifact, capture.sha256); if src < 0 { return false; }
    var manifest = str(""); var rows = str(topology_rows_header); var labels = dictionary<const u8[:], TaskGraphLabel> {}; var names = str("");
    let projected = visit_official_tree(capture, raw, manifest) { r =>
        let node = starts_with(r.entity, selector.kind);
        if node && r.relation == label_relation && r.certainty == "raw" && starts_with(r.value, "=") {
            let prior = labels.get(r.entity); if prior { prior.duplicate = true; }
            else if identity_text(r.text) { let at = names.len; names.append(r.entity); let a = names.len; names.append(r.text); let z = names.len; names.append(r.locator); labels.insert(names[at..a], TaskGraphLabel { names[a..z], names[z..] }); }
        }
        identity_official_row(ix, src, r, kind, "TreeNode:") &&
            (!(r.relation == selector.edge || node && contains([selector.membership.relation, selector.root.relation, selector.mark.relation], r.relation)) || official_row_tsv(rows, r))
    };
    if !projected { ix.failed = true; return false; }
    fn bind_graph(g: DeriveGraph&, selected: DerivedLineage&) -> bool {
        var by_record = dictionary<const u8[:], i32> {}; for r, i in ix.records { if r.source == src { by_record.insert(r.record, i as i32); } }
        var nodes: TaskGraphNode[>..] = [];
        for n, i in selected.nodes {
            let found = by_record.get(n.entity);
            if found { let r = ix.records[found]; let matched = ix.identity_lookup(scope, r.key); nodes.push(TaskGraphNode { key: r.key, unique: matched.status == IdentityStatus.Unique }); }
            else { nodes.push(TaskGraphNode {}); }
            let label = labels.get(n.entity); if label {
                if label.duplicate { return false; }
                nodes[i].label = task_binding_text(b, label.label); nodes[i].locator = task_binding_text(b, label.locator); nodes[i].label_seen = true;
            }
        }
        var paths = DerivedPaths {}; if !derive_rooted(g, selected.roots, paths) { return false; }
        var marks: DerivedMark[>..] = []; if !derive_marked(g, paths, selected.marks, marks) { return false; }
        if !task_graph_compare(b, ix, g, selected, nodes, paths, scope, artifact, capture.sha256, capture.revision, selector) { return false; }
        for node, i in nodes {
            if !node.unique { continue; }
            let at = i as i32; let state = paths.states[at];
            for col in columns {
                var candidate: i32 = -1; var reason: const u8[:] = if state.distance < 0 { "unreached_selected_root" } else if selected.unresolved_edge > 0 || selected.unresolved_root > 0 || selected.unresolved_mark > 0 { "unresolved_selected_graph_observation" } else { "" }; var held = reason.len > 0; var empty = false;
                if !held && col.mode == "predecessor" {
                    if state.distance == 0 { empty = true; }
                    else { let seen = derive_predecessors(g, paths, at) { step => let p = derive_arc(g, step).src; if candidate < 0 { candidate = p; } else if candidate != p { held = true; } }; if !seen || candidate < 0 { held = true; } if held { reason = "ambiguous_or_missing_predecessor"; } }
                } else if !held {
                    let m = marks[at]; if m.count == 1 && !m.unmarked { candidate = m.candidate; } else if m.count == 0 && m.unmarked { empty = true; } else { held = true; reason = "competing_marked_or_unmarked_paths"; }
                }
                if candidate >= 0 && (!nodes[candidate].label_seen || !nodes[candidate].unique) { held = true; reason = "missing_or_ambiguous_candidate_identity_or_label"; }
                var locator = str("membership=", split(selected.nodes[at].member, '\t')[1]); var value = str("");
                if !held {
                    if empty { if col.empty.len > 0 { value.append(col.empty); } else { held = true; reason = "no_declared_empty_value"; } }
                    else { value.append(nodes[candidate].label); format(locator, ";candidate=", selected.nodes[candidate].entity, ";label=", nodes[candidate].locator, ";shortest_vertex_paths=", if state.paths >= 2 { "at_least_two" } else { "one" }, ";witness=representative_path"); }
                    var cursor = at; var found = candidate == at; var depth = 0;
                    while paths.states[cursor].distance > 0 && depth < 64 {
                        let arc = derive_arc(g, paths.states[cursor].step); let witness = selected.witnesses[arc.witness]; format(locator, ";edge=", if paths.states[cursor].step < 0 { "reverse:" } else { "forward:" }, split(witness, '\t')[1]); cursor = arc.src; found = found || cursor == candidate; depth++;
                    }
                    if paths.states[cursor].distance != 0 || (!empty && !found) || locator.len > 4096 { held = true; reason = "representative_path_unavailable_or_over_budget"; }
                    else if selected.nodes[cursor].root.len > 0 { format(locator, ";root=", selected.nodes[cursor].entity, ";root_locator=", split(selected.nodes[cursor].root, '\t')[1]); }
                }
                if held { value.clear(); locator.clear(); format(locator, "membership=", split(selected.nodes[at].member, '\t')[1]); }
                if !task_binding_cell(b, node.key, col.column, value, artifact, capture.sha256, selected.nodes[at].entity, locator, held, false, if !empty && col.render == "link_label" { "literal_link_label" } else { "bytes" }, reason) { return false; }
            }
        }
        return true;
    }
    return with_lineage_graph(rows, selector, DeriveBudget { 10000, 100000 }, bind_graph);
}
