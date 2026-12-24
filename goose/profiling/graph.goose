namespace profiling;
import std;

// One occurrence, two linked indexes. IDs are local to the reported build
// and layout digest. Relation columns are physical, zero based, not aliases.
struct Heads { outgoing: i32 = -1, incoming: i32 = -1 }
struct Relation { source: i32, target: i32, column: i32 }
struct Edge { src: i32, dst: i32, rel: i32, element: i32, next: i32, prev: i32 }
root struct Graph {
    bases: i32[>..] = [], heads: Heads[>..] = [],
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

// Strict descent and correct ownership preclude cycles and repeated IDs.
// Matching the total in each direction then proves no occurrence is absent.
fn valid(g: Graph&) -> bool {
    for reverse in [false, true] {
        var count = 0;
        var table_id = 0;
        for h, node in g.heads {
            while table_id + 1 < g.bases.len && g.bases[table_id + 1] <= node { table_id++; }
            var id = if reverse { h.incoming } else { h.outgoing };
            var limit = g.edges.len;
            while id != -1 {
                if id < 0 || id >= limit { return false; }
                let e = g.edges[id];
                if (if reverse { e.dst } else { e.src }) != node { return false; }
                if e.rel < 0 || e.rel >= g.relations.len || e.element < 0 { return false; }
                let r = g.relations[e.rel];
                if (if reverse { r.target } else { r.source }) != table_id { return false; }
                limit = id;
                id = if reverse { e.prev } else { e.next };
                count++;
            }
        }
        if count != g.edges.len { return false; }
    }
    return true;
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
    var seen: bool[>..] = [];
    seen.resize(g.heads.len, false);
    var queue: i32[>..] = [];
    for start in starts {
        if !seen[start] { seen[start] = true; queue.push(start); }
    }
    var at = 0;
    for depth in hops {
        let end = queue.len;
        if at == end { break; }
        while at < end {
            let current = queue[at]; at++;
            g.each(current, true) { e =>
                if !seen[e.src] {
                    seen[e.src] = true;
                    queue.push(e.src);
                    F(e.src as i64, depth + 1, current as i64);
                }
            };
        }
    }
}

struct Dependency { first: i64 = -1, occurrences: i64 = 0, sources: i64 = 0 }

// Iterate by source so repeated list elements never inflate the number of
// affected rows, even when a row references several destinations.
fn dependencies(g: Graph&) -> Dependency[>..] {
    var result: Dependency[>..] = [];
    result.resize(g.relations.len, Dependency {});
    var seen: i32[>..] = [];
    seen.resize(g.relations.len, -1);
    for head, row in g.heads {
        var id = head.outgoing;
        while id >= 0 {
            let e = g.edges[id];
            if seen[e.rel] != row {
                result[e.rel].sources++;
                seen[e.rel] = e.src;
            }
            result[e.rel].occurrences++;
            if result[e.rel].first < 0 || id < result[e.rel].first { result[e.rel].first = id; }
            id = e.next;
        }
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
