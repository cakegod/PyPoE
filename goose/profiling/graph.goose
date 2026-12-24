namespace profiling;
import dictionary;
import game from "../game";
import std;

// One occurrence, two linked indexes. IDs are local to the reported build
// and layout digest. Relation columns are physical, zero based, not aliases.
struct Heads { outgoing: i32 = -1, incoming: i32 = -1 }
struct Relation { source: i32, target: i32, column: i32 }
struct Edge { src: i32, dst: i32, rel: i32, element: i32, next: i32, prev: i32 }
root struct Graph {
    bases:     i32[>..]      = [], heads: Heads[>..] = [],
    relations: Relation[>..] = [], edges: Edge[>..] = [],
}

fn table(g: Graph&, rows: i64) {
    if rows < 0 || rows > 2147483647 - g.heads.len { abort("graph row limit"); }
    if g.bases.len >= 2147483647 { abort("graph table limit"); }
    g.bases.push(g.heads.len as i32);
    g.heads.push_n(Heads {}, rows);
}

fn owner(g: Graph&, node: i64) -> i64 {
    var lo = 0;
    var hi = g.bases.len;
    while lo < hi {
        let mid = (lo + hi) / 2;
        if g.bases[mid] <= node { lo = mid + 1; } else { hi = mid; }
    }
    return lo - 1;
}

fn relation(g: Graph&, source: i64, target: i64, column: i64) {
    if g.relations.len >= 2147483647 || column < 0 || column > 2147483647 || source < 0 || target < 0 || source >= g.bases.len || target >= g.bases.len { abort("invalid graph relation"); }
    g.relations.push(Relation { source as i32, target as i32, column as i32 });
}

// Only called for checked matches. Every new link points to a smaller ID.
fn add(g: Graph&, row: i64, target: i64, element: i64) {
    if g.edges.len >= 2147483647 || element < 0 || element > 2147483647 { abort("graph edge limit"); }
    let id = g.edges.len as i32;
    let rel = (g.relations.len - 1) as i32;
    let r = g.relations[rel];
    let src = (g.bases[r.source] + row) as i32;
    let dst = (g.bases[r.target] + target) as i32;
    g.edges.push(Edge { src, dst, rel, element as i32, g.heads[src].outgoing, g.heads[dst].incoming });
    g.heads[src].outgoing = id;
    g.heads[dst].incoming = id;
}

// Replay links in insertion order. Each predecessor and final head must
// match exactly, proving both indexes contain every occurrence once.
fn valid(g: Graph&) -> bool {
    var heads: Heads[>..] = [];
    heads.push_n(Heads {}, g.heads.len);
    let bases = g.bases[..];
    var last = 0;
    for start in bases {
        if start < last || start > heads.len { return false; }
        last = start;
    }
    fn owns(table: i32, node: i32) -> bool {
        return table >= 0 && table < bases.len && node >= bases[table]
            && node < (if table + 1 < bases.len { bases[table + 1] as i64 } else { heads.len });
    }
    var relation: i32 = -1;
    for e, i in g.edges {
        if e.rel < relation || e.rel < 0 || e.rel >= g.relations.len || e.element < 0 { return false; }
        relation = e.rel;
        let r = g.relations[e.rel];
        if !owns(r.source, e.src) || !owns(r.target, e.dst) { return false; }
        if heads[e.src].outgoing != e.next || heads[e.dst].incoming != e.prev { return false; }
        heads[e.src].outgoing = i as i32;
        heads[e.dst].incoming = i as i32;
    }
    return heads[..] == g.heads[..];
}

fn each<F>(g: Graph&, node: i64, reverse: bool) {
    let h = g.heads[node];
    var id = if reverse { h.incoming } else { h.outgoing };
    while id >= 0 {
        let e = g.edges[id];
        F(e);
        id = if reverse { e.prev } else { e.next };
    }
}

fn impact<F>(g: Graph&, start: i64, hops: i64) {
    g.impact_many([start as i32], hops) { node, depth, via => F(node, depth); };
}

fn impact_many<F>(g: Graph&, starts: i32[:], hops: i64) {
    if starts.len == 0 { return; }
    var seen: bool[>..] = [];
    seen.resize(g.heads.len, false);
    var first:  i32[>..] = [];
    var second: i32[>..] = [];
    for start in starts {
        if !seen[start] { seen[start] = true; first.push(start); }
    }
    // A visited row need not remain in the queue after its layer. Reuse
    // both frontiers and retain only the visitation flags.
    fn advance(from: i32[:], to: i32[>..]&, depth: i64) {
        for current in from {
            g.each(current, true) { e =>
                if !seen[e.src] {
                    seen[e.src] = true;
                    to.push(e.src);
                    F(e.src as i64, depth, current as i64);
                }
            };
        }
    }
    for depth in hops {
        if depth % 2 == 0 {
            if first.len == 0 { break; }
            advance(first[..], second, depth + 1); first.clear();
        } else {
            if second.len == 0 { break; }
            advance(second[..], first, depth + 1); second.clear();
        }
    }
}

struct Dependency { first: i64 = -1, occurrences: i64 = 0, sources: i64 = 0 }

// Each relation is emitted as a contiguous run. Raw DAT source rows are
// ordered, but an arbitrary-order snapshot can revisit a source later.
fn dependencies(g: Graph&) -> Dependency[>..] {
    var result: Dependency[>..] = [];
    result.resize(g.relations.len, Dependency {});
    var start = 0;
    while start < g.edges.len {
        let rel = g.edges[start].rel;
        var end = start;
        var previous: i32 = -1;
        var sources = 0;
        var ordered = true;
        while end < g.edges.len && g.edges[end].rel == rel {
            let src = g.edges[end].src;
            if src < previous { ordered = false; }
            if src != previous { sources++; previous = src; }
            end++;
        }
        if !ordered {
            // Only allocate for a nonmonotone run, bounded to its source
            // table (not the whole graph).
            let table = g.relations[rel].source;
            let base = g.bases[table];
            let after = if table + 1 < g.bases.len { g.bases[table + 1] as i64 } else { g.heads.len };
            var seen: bool[>..] = [];
            seen.resize(after - base, false);
            sources = 0;
            for e in g.edges[start..end] {
                let row = e.src - base;
                if !seen[row] { sources++; seen[row] = true; }
            }
        }
        result[rel] = Dependency { start, end - start, sources };
        start = end;
    }
    return result;
}

// Unique roots. Emit every occurrence once, including self links and repeated
// list entries. The source root owns an edge between two roots.
fn neighborhood<F>(g: Graph&, roots: i32[:]) {
    var selected: bool[>..] = []; selected.resize(g.heads.len, false);
    for node in roots { selected[node] = true; }
    for node in roots {
        g.each(node, false) { e => F(e); };
        g.each(node, true) { e => if !selected[e.src] { F(e); } };
    }
}

// Keep edge IDs, not just parents: two references to the same target may
// come from different columns or list positions.
fn witness(g: Graph&, start: i32, goal: i32) -> i32[>..], bool {
    var result: i32[>..] = [];
    if start == goal { return result, true; }
    var via:   i32[>..] = []; via.resize(g.heads.len, -1);
    var queue: i32[>..] = []; queue.push(start);
    var next = 0;
    while next < queue.len && via[goal] < 0 {
        var edge = g.heads[queue[next]].outgoing; next++;
        while edge >= 0 {
            let e = g.edges[edge];
            if e.dst != start && via[e.dst] < 0 { via[e.dst] = edge; queue.push(e.dst); }
            edge = e.next;
        }
    }
    if via[goal] < 0 { return result, false; }
    var node = goal;
    while node != start { result.push(via[node]); node = g.edges[via[node]].src; }
    for i in result.len / 2 { let j = result.len - 1 - i; let tmp = result[i]; result[i] = result[j]; result[j] = tmp; }
    return result, true;
}

// Offsets into one byte arena; node order follows the profiler's table bases.
root struct Identities { text: u8[>..] = [], ends: i32[>..] = [] }
fn record(ids: Identities&, key: u8[:]) {
    ids.text.append(key); ids.ends.push(ids.text.len as i32);
}
fn identity(ids: Identities&, node: i64) -> const u8[:] {
    let at = if node == 0 { 0 } else { ids.ends[node - 1] as i64 };
    return ids.text[at..ids.ends[node]];
}
fn resolve(ids: Identities&, base: i64, rows: i64, key: u8[:]) -> i64 {
    var hit = -1;
    if key.len == 0 { return hit; }
    for row in rows {
        if ids.identity(base + row) != key { continue; }
        if hit >= 0 { return -2; }
        hit = base + row;
    }
    return hit;
}

// A zero-weight match blocks fallback. A broken pair is not "no matching tag".
fn spawn_slot(tags: game::Cells, weights: game::Cells, active: bool[:]) -> i64 {
    if tags.count != weights.count { return -2; }
    var hit = -1;
    for i in tags.count {
        let id = tags.integer(i);
        if tags.missing(i) || weights.missing(i) || id < 0 || id >= active.len { return -2; }
        if hit < 0 && active[id] { hit = i; }
    }
    return hit;
}

// A PSG has its own node namespace. Only traverse neighbours present in that
// file, never stitch together skill trees that happen to use the same IDs.
fn topology(g: Graph&, tree: game::PassiveTree&) {
    g.table(tree.rows.len); g.relation(0, 0, 0);
    for branch, row in tree.rows {
        var j = branch.first;
        while j >= 0 {
            let target = tree.ids.get(tree.arcs[j].target);
            if target { g.add(row, target, j); }
            j = tree.arcs[j].next;
        }
    }
}

// A duplicate invalidates both occurrences. Never merge unrelated rows or
// synthesize a patch-independent ID from a local row ordinal.
fn mark_keys(ids: Identities&, valid: bool[:], base: i64, rows: i64) {
    var seen = dictionary<const u8[:], i64> {};
    for row in rows {
        let node = base + row; let key = ids.identity(node);
        if key.len == 0 || contains(key, '\t') || contains(key, '\n') || contains(key, '\r') { continue; }
        let existing = seen.get(key);
        if existing { valid[existing] = false; }
        else { seen.insert(key, node); valid[node] = true; }
    }
}

fn append_key(ids: Identities&, out: u8[>..]&, scope: u8[:], kind: u8[:], node: i64, row: i64, keyed: bool) {
    if keyed { format(out, kind, ":", ids.identity(node)); }
    else { format(out, scope, "/", kind, ":", row); }
}

// Each edge pair is a conjunction; different pairs reaching the same node are
// alternative proofs. A withdrawn middle record deactivates just its terms.
fn compose<F>(g: Graph&, root: i32, target: i64, withdrawn: i32) {
    var a = g.heads[root].outgoing;
    while a >= 0 {
        let first = g.edges[a]; var b = g.heads[first.dst].outgoing;
        while b >= 0 {
            let second = g.edges[b];
            if g.relations[second.rel].target == target { F(a, b, first.dst != withdrawn); }
            b = second.next;
        }
        a = first.next;
    }
}
struct Motif { left: i32, right: i32, first: i32, last: i32, gap: i32, paths: i64 = 0, sources: i64 = 0 }
fn motifs(g: Graph&, source: i64, rows: i64, target: i64) -> Motif[>..] {
    var patterns: Motif[>..] = []; var seen = dictionary<u64, i64> {};
    let base = g.bases[source];
    for row in rows {
        let node = base + row as i32;
        g.compose(node, target, -1) { a, b, kept =>
            let x = g.edges[a].rel; let y = g.edges[b].rel;
            let key = ((x as u64) << 32) | (y as u64);
            seen.update(key, patterns.len) { index =>
                if index == patterns.len { patterns.push(Motif { x, y, node, base - 1, -1 }); }
                let m = &patterns[index]; m.paths++;
                if node != m.last {
                    if m.gap < 0 && node > m.last + 1 { m.gap = m.last + 1; }
                    m.last = node; m.sources++;
                }
            };
        };
    }
    for m, i in patterns { if m.gap < 0 && m.last + 1 < base + rows { patterns[i].gap = m.last + 1; } }
    return patterns;
}

struct Diffusion { rounds: i64 = 0, residual: f64 = 0.0, degree: u32[>..] = [] }
// Personalized PageRank on the undirected occurrence graph. Stream both
// directions in one pass over edges; no transpose or second graph allocation.
fn diffuse(g: Graph&, seed: i32, scores: f64[>..]&) -> Diffusion {
    let n = g.heads.len;
    var r = Diffusion {}; r.degree.resize(n, 0);
    for e in g.edges { r.degree[e.src]++; r.degree[e.dst]++; }
    scores.clear(); scores.resize(n, 0.0); scores[seed] = 1.0;
    if r.degree[seed] == 0 { return r; }
    var next:  f64[>..] = []; next.resize(n, 0.0);
    var share: f64[>..] = []; share.resize(n, 0.0);
    for round in 40 {
        next[seed] = 0.25;
        for value, i in scores { if r.degree[i] > 0 { share[i] = 0.75 * value / r.degree[i]; } }
        for e in g.edges { next[e.src] += share[e.dst]; next[e.dst] += share[e.src]; }
        r.residual = 0.0; r.rounds++;
        for value, i in next { r.residual += abs(value - scores[i]); scores[i] = value; next[i] = 0.0; }
        if r.residual < 0.0001 { break; }
    }
    return r;
}

// A mandatory interior vertex must be on any witness path. Each bit is one
// reachability experiment with a different witness vertex removed. Propagate
// only newly reachable bits; cycles cannot keep an experiment alive forever.
struct ReachMask { blocked: u64 = 0, reached: u64 = 0, pending: u64 = 0 }
fn unavoidable(g: Graph&, start: i32, goal: i32, path: i32[:]) -> bool[>..] {
    var result: bool[>..] = [];
    if path.len < 2 { return result; }
    var state: ReachMask[>..] = []; var queue: i32[>..] = [];
    while result.len < path.len - 1 {
        state.clear(); state.resize(g.heads.len, ReachMask {});
        let count = min(64, path.len - 1 - result.len);
        var mask: u64 = 0;
        for i in count {
            let bit = (1 as u64) << i; mask |= bit;
            state[g.edges[path[result.len + i]].dst].blocked = bit;
        }
        state[start].pending = mask; state[start].reached = mask;
        queue.clear(); queue.push(start);
        while queue.len > 0 && state[goal].reached != mask {
            let current = queue.pop();
            let delta = state[current].pending; state[current].pending = 0;
            g.each(current, false) { e =>
                let next = &state[e.dst];
                let fresh = delta & ~(next.blocked | next.reached);
                if fresh != 0 {
                    if next.pending == 0 { queue.push(e.dst); }
                    next.pending |= fresh; next.reached |= fresh;
                }
            };
        }
        for i in count { result.push((state[goal].reached & ((1 as u64) << i)) == 0); }
    }
    return result;
}
