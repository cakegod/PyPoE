namespace maintainer;
import std;
import dictionary;

// The caller selects an exact vertex universe, roots, edge predicate and
// orientation. A witness is a source-record ordinal, not an inferred identity.
enum DeriveMode { Directed, Undirected }
enum DeriveStatus { Complete, Disconnected, Limited, Invalid }
struct DeriveArc { src: i32, dst: i32, witness: i32 }
struct DeriveBudget { nodes: i64 = 1000000, arcs: i64 = 4000000 }
root struct DeriveGraph {
    arcs:     const DeriveArc[:], mode: DeriveMode,
    forward:  i32[>..] = [], backward: i32[>..] = [],
    outgoing: i32[>..] = [], incoming: i32[>..] = [],
}

// Stable-order CSR, with signed step IDs (zero = absent). A negative step
// traverses the same source occurrence in the opposite direction. No edge
// strings, duplicated arc records, or per-node containers.
fn with_derive_graph<F>(nodes: i64, arcs: DeriveArc[:], mode: DeriveMode, budget: DeriveBudget = DeriveBudget {}) -> bool {
    if nodes < 0 || nodes > 1000000 || nodes > budget.nodes || arcs.len > 4000000 || arcs.len > budget.arcs { return false; }
    var g = DeriveGraph { arcs, mode, .. };
    g.forward.resize(nodes + 1, 0); g.backward.resize(nodes + 1, 0);
    for a in arcs {
        if a.src < 0 || a.src >= nodes || a.dst < 0 || a.dst >= nodes || a.witness < 0 { return false; }
        g.forward[a.src + 1]++; g.backward[a.dst + 1]++;
        if mode == DeriveMode.Undirected && a.src != a.dst { g.forward[a.dst + 1]++; g.backward[a.src + 1]++; }
    }
    for i in 1..nodes + 1 { g.forward[i] += g.forward[i - 1]; g.backward[i] += g.backward[i - 1]; }
    let count = g.forward[nodes]; g.outgoing.resize(count, 0); g.incoming.resize(count, 0);
    fn add(src: i32, dst: i32, step: i32) {
        g.forward[src + 1]--; g.backward[dst + 1]--;
        g.outgoing[g.forward[src + 1]] = step; g.incoming[g.backward[dst + 1]] = step;
    }
    // Consume end offsets backwards, then shift once to recover starts.
    for i in arcs.len { let j = arcs.len - 1 - i; let a = arcs[j]; let step = (j + 1) as i32;
        if mode == DeriveMode.Undirected && a.src != a.dst { add(a.dst, a.src, -step); }
        add(a.src, a.dst, step);
    }
    for i in nodes { g.forward[i] = g.forward[i + 1]; g.backward[i] = g.backward[i + 1]; }
    g.forward[nodes] = count; g.backward[nodes] = count; return F(g);
}
fn derive_node_count(g: DeriveGraph&) -> i64 { return g.forward.len - 1; }
fn derive_arc(g: DeriveGraph&, step: i32) -> DeriveArc {
    let a = g.arcs[abs(step) - 1];
    return if step > 0 { a } else { DeriveArc { a.dst, a.src, a.witness } };
}
fn derive_steps(g: DeriveGraph&, node: i32, reverse: bool = false) -> const i32[:] {
    return if reverse { g.incoming[g.backward[node]..g.backward[node + 1]] } else { g.outgoing[g.forward[node]..g.forward[node + 1]] };
}
struct DerivedState { distance: i32 = -1, step: i32 = 0, paths: u8 = 0 }
root struct DerivedPaths { states: DerivedState[>..] = [], order: i32[>..] = [] }

// Complete breadth-first search of the supplied graph. Missing from this
// rooted graph is not global absence. Parallel observations of an identical
// vertex step must not create another vertex path. 2 means at least two.
fn derive_rooted(g: DeriveGraph&, roots: i32[:], out: DerivedPaths&) -> bool {
    let n = derive_node_count(g); if roots.len == 0 || roots.len > n || out.states.len != 0 || out.order.len != 0 { return false; }
    for root in roots { if root < 0 || root >= n { return false; } }
    out.states.resize(n, DerivedState {});
    for root in roots { if out.states[root].distance < 0 { out.states[root] = DerivedState { 0, 0, 1 }; out.order.push(root); } }
    var i = 0;
    while i < out.order.len {
        let v = out.order[i]; i++; let current = out.states[v]; let distance = current.distance + 1;
        for step in derive_steps(g, v) {
            let a = derive_arc(g, step); let state = out.states[a.dst];
            if state.distance < 0 { out.states[a.dst] = DerivedState { distance, step, current.paths }; out.order.push(a.dst); }
            else if state.distance == distance && state.paths == 1 && derive_arc(g, state.step).src != v { out.states[a.dst].paths = 2; }
        }
    }
    return true;
}
fn derive_predecessors<F>(g: DeriveGraph&, paths: DerivedPaths&, target: i32) -> bool {
    if target < 0 || target >= derive_node_count(g) || paths.states.len != derive_node_count(g) { return false; }
    let d = paths.states[target].distance; if d < 0 { return false; } if d == 0 { return true; }
    for step in derive_steps(g, target, true) {
        if paths.states[derive_arc(g, step).src].distance == d - 1 { F(step); }
    }
    return true;
}

// Nearest marked vertex on each shortest rooted path (strict ancestor, not
// including target). The set summary saturates at two DISTINCT candidates.
// unmarked means at least one shortest path reaches a root without a mark.
// Exact candidates & witnesses are available by a bounded reverse walk.
struct DerivedMark { candidate: i32 = -1, count: u8 = 0, unmarked: bool = false }
fn derive_marked(g: DeriveGraph&, paths: DerivedPaths&, marks: bool[:], out: DerivedMark[>..]&) -> bool {
    let n = derive_node_count(g);
    if paths.states.len != n || marks.len != n || out.len != 0 { return false; }
    out.resize(n, DerivedMark {});
    for node in paths.order {
        let d = paths.states[node].distance;
        if d == 0 { out[node].unmarked = true; continue; }
        var value = DerivedMark {};
        for step in derive_steps(g, node, true) {
            let prev = derive_arc(g, step).src;
            if paths.states[prev].distance != d - 1 { continue; }
            let other = if marks[prev] { DerivedMark { prev, 1, false } } else { out[prev] };
            value.unmarked = value.unmarked || other.unmarked;
            if other.count == 0 { continue; }
            if value.count == 0 { value.count = other.count; value.candidate = other.candidate; }
            else if value.count != 1 || other.count != 1 || value.candidate != other.candidate { value.count = 2; value.candidate = -1; }
        }
        out[node] = value;
    }
    return true;
}
fn with_derive_nearest<F>(g: DeriveGraph&, paths: DerivedPaths&, marks: bool[:], target: i32, budget: i64) -> DeriveStatus {
    let n = derive_node_count(g);
    if marks.len != n || paths.states.len != n || target < 0 || target >= n || budget < 0 { return DeriveStatus.Invalid; }
    if paths.states[target].distance < 0 { return DeriveStatus.Disconnected; }
    var towards: i32[>..] = []; towards.resize(n, 0);
    var queue:   i32[>..] = []; var candidates: i32[>..] = []; queue.push(target);
    var at = 0; var used = 0; var unmarked = false;
    while at < queue.len {
        let node = queue[at]; at++; let distance = paths.states[node].distance;
        if node != target && marks[node] { candidates.push(node); continue; }
        if distance == 0 { unmarked = true; continue; }
        for step in derive_steps(g, node, true) {
            if used >= budget { return DeriveStatus.Limited; } used++;
            let prev = derive_arc(g, step).src;
            if paths.states[prev].distance == distance - 1 && towards[prev] == 0 {
                towards[prev] = step; queue.push(prev);
            }
        }
    }
    return if F(candidates[..], towards[..], unmarked) { DeriveStatus.Complete } else { DeriveStatus.Invalid };
}

// Cycle is a structural property of the supplied reachable graph, not an
// impossibility of shortest rooted distances. For undirected graphs remove
// parallel observations before cycle detection (ordinary backtracking or a
// mirrored pair isn't a simple cycle). Self loops are cycles in either mode.
fn derive_cycle(g: DeriveGraph&, paths: DerivedPaths&) -> bool {
    let n = derive_node_count(g); if paths.states.len != n { return false; }
    var degree: i32[>..] = []; degree.resize(n, 0);
    if g.mode == DeriveMode.Directed {
        for node in paths.order { for step in derive_steps(g, node) { degree[derive_arc(g, step).dst]++; } }
        var queue: i32[>..] = []; for node in paths.order { if degree[node] == 0 { queue.push(node); } }
        var i = 0; while i < queue.len {
            let v = queue[i]; i++; for step in derive_steps(g, v) {
                let d = derive_arc(g, step).dst; degree[d]--; if degree[d] == 0 { queue.push(d); }
            }
        }
        return i != paths.order.len;
    }
    // Union by size, path compression. Reuse an O(V) neighbor stamp array
    // instead of an O(E) unordered-pair set for parallel occurrence dedup.
    degree.fill(-1); var stamp: i32[>..] = []; stamp.resize(n, -1);
    fn root(node: i32) -> i32 {
        var i = node; while degree[i] >= 0 { i = degree[i]; }
        var j = node; while degree[j] >= 0 { let next = degree[j]; degree[j] = i; j = next; } return i;
    }
    for node in paths.order {
        for step in derive_steps(g, node) {
            let d = derive_arc(g, step).dst; if d < node || stamp[d] == node { continue; } stamp[d] = node;
            let a = root(node); let b = root(d); if a == b { return true; }
            if degree[a] > degree[b] { degree[b] += degree[a]; degree[a] = b; } else { degree[a] += degree[b]; degree[b] = a; }
        }
    }
    return false;
}

// This adapter consumes rows from a validated, exact-source projector in the
// SAME operation. It does not authenticate a TSV or infer missing metadata.
// Membership/mark/root predicates are existential exact raw observations.
// Edges are an induced graph of selected source-local records. Boundary and
// unresolved evidence remain explicit, so absence isn't promoted to a claim.
struct LineagePredicate { relation: const u8[:], value: const u8[:] }
struct DeriveLineageSelector {
    source: i64, kind: const u8[:], membership: LineagePredicate, root: LineagePredicate, mark: LineagePredicate,
    edge:   const u8[:], mode: DeriveMode = DeriveMode.Directed, reverse: bool = false,
}
struct DerivedLineageNode { entity: const u8[:], member: const u8[:], root: const u8[:] = "", mark: const u8[:] = "" }
root struct DerivedLineage {
    nodes:             DerivedLineageNode[>..] = [], witnesses: const u8[:][>..] = [],
    roots:             i32[>..]                = [], marks: bool[>..] = [],
    unresolved_member: i64                     = 0, unresolved_root: i64 = 0, unresolved_mark: i64 = 0, unresolved_edge: i64 = 0, boundary_edges: i64 = 0,
}
fn derive_predicate_valid(p: LineagePredicate, optional: bool = false) -> bool {
    return if p.relation.len == 0 { optional && p.value.len == 0 } else { topology_text(p.relation) && topology_text(p.value) };
}
fn derive_matches(p: LineagePredicate, relation: u8[:], value: u8[:]) -> bool {
    return p.relation.len > 0 && relation == p.relation && value == p.value;
}
fn with_lineage_graph<F>(rows: u8[:], selector: DeriveLineageSelector, budget: DeriveBudget = DeriveBudget {}) -> bool {
    if rows.len > topology_limit || !starts_with(rows, topology_rows_header) || selector.source < 0 ||
       selector.kind.len < 2 || !ends_with(selector.kind, ":") || contains(selector.kind[..selector.kind.len - 1], ':') || !entity_id(str(selector.kind, "x")) ||
       !topology_text(selector.edge) || !derive_predicate_valid(selector.membership) ||
       !derive_predicate_valid(selector.root, true) || !derive_predicate_valid(selector.mark, true) { return false; }
    var selected = DerivedLineage {}; var ids = dictionary<const u8[:], i32> {};
    let body = rows[topology_rows_header.len..];
    // Two streaming scans: membership first, then only selected metadata
    // and induced edges. Store only selected node/edge witnesses, borrowed
    // directly from the verified projector buffer.
    var rest: const u8[:] = body;
    while rest.len > 0 {
        let row, next, more = split_once(rest, '\n'); rest = next;
        let fields = split(row, '\t'); if !more || fields.len != 7 { return false; }
        let src = canonical_natural(fields[0]); if src < 0 { return false; }
        if src != selector.source || !starts_with(fields[2], selector.kind) || fields[3] != selector.membership.relation { continue; }
        if fields[6] != "raw" { selected.unresolved_member++; continue; }
        if fields[4] != selector.membership.value { continue; }
        let entity = fields[2]; if !entity_id(entity) || !topology_text(fields[1]) { return false; }
        if !ids.contains(entity) {
            if selected.nodes.len >= budget.nodes || selected.nodes.len >= 1000000 { return false; }
            ids.insert(entity, selected.nodes.len as i32); selected.nodes.push(DerivedLineageNode { entity, row, .. }); selected.marks.push(false);
        }
    }
    var arcs: DeriveArc[>..] = []; rest = body;
    while rest.len > 0 {
        let row, next, more = split_once(rest, '\n'); rest = next;
        let fields = split(row, '\t'); if !more || fields.len != 7 { return false; }
        if canonical_natural(fields[0]) != selector.source { continue; }
        let src = ids.get(fields[2]); let relation = fields[3]; let value = fields[4]; let direct = fields[6] == "raw";
        if src {
            if selector.root.relation.len > 0 && relation == selector.root.relation {
                if !direct { selected.unresolved_root++; }
                else if derive_matches(selector.root, relation, value) && selected.nodes[src].root.len == 0 {
                    selected.nodes[src].root = row; selected.roots.push(src);
                }
            }
            if selector.mark.relation.len > 0 && relation == selector.mark.relation {
                if !direct { selected.unresolved_mark++; }
                else if derive_matches(selector.mark, relation, value) && selected.nodes[src].mark.len == 0 {
                    selected.nodes[src].mark = row; selected.marks[src] = true;
                }
            }
        }
        if relation != selector.edge { continue; }
        let dst = ids.get(value);
        if !src && !dst { continue; }
        if !direct { selected.unresolved_edge++; continue; }
        if value == "=[]" || value == "=null" { continue; }
        if !entity_id(value) || !topology_text(fields[1]) { selected.unresolved_edge++; continue; }
        if !src || !dst { selected.boundary_edges++; continue; }
        if arcs.len >= budget.arcs || arcs.len >= 4000000 { return false; }
        let id = selected.witnesses.len as i32; selected.witnesses.push(row);
        arcs.push(if selector.reverse { DeriveArc { dst, src, id } } else { DeriveArc { src, dst, id } });
    }
    return with_derive_graph(selected.nodes.len, arcs, selector.mode, budget) { g => F(g, selected) };
}
