namespace profiling;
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
