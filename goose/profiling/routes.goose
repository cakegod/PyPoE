namespace profiling;
import std;

struct Visit { node: i32, parent: i32, steps: i32, weight: i32 }
// FIFO ensures nondecreasing distance. Only a strictly better secondary
// cost can survive at a later distance. Keep one witness per cost pair.
fn frontier(g: Graph&, start: i32, target: i32, marked: bool[:], visits: Visit[>..]&) -> i32[>..] {
    var hits:   i32[>..] = []; var best: i32[>..] = []; best.resize(g.heads.len, 2147483647);
    var latest: i32[>..] = []; latest.resize(g.heads.len, -1);
    visits.clear(); visits.push(Visit { start, -1, 0, 0 }); best[start] = 0;
    var at = 0;
    while at < visits.len {
        let parent = at as i32; let label = visits[at]; at++;
        if label.node == target { hits.push(parent); if label.weight == 0 { break; } continue; }
        if label.weight >= best[target] { continue; }
        g.each(label.node, false) { e =>
            var weight = label.weight; if marked[e.dst] { weight++; }
            if weight < best[e.dst] {
                if visits.len >= 4000000 { abort("route label budget"); }
                best[e.dst] = weight; let hit = latest[e.dst];
                let update = Visit { e.dst, parent, label.steps + 1, weight };
                if hit >= 0 && visits[hit].steps == update.steps { visits[hit] = update; }
                else { latest[e.dst] = visits.len as i32; visits.push(update); }
            }
        };
    }
    return hits;
}

// Takahashi–Matsuyama shortest-path heuristic for unit-cost undirected
// trees. Multi-source BFS grows one connected solution, never a path union
// computed independently from the start.
fn connect_targets(g: Graph&, terminals: i32[:]) -> i32[>..], bool {
    var result: i32[>..]  = []; if terminals.len == 0 { return result, false; }
    var wanted: bool[>..] = []; wanted.resize(g.heads.len, false); var remaining = 0;
    for id in terminals { if !wanted[id] { wanted[id] = true; remaining++; } }
    wanted[terminals[0]] = false; remaining--;
    var tree: i32[>..] = []; tree.push(terminals[0]);
    var via:  i32[>..] = []; var queue: i32[>..] = [];
    while remaining > 0 {
        queue.clear(); via.clear(); via.resize(g.heads.len, -1);
        for id in tree { via[id] = -2; queue.push(id); }
        var at = 0; var goal: i32 = -1;
        while at < queue.len {
            let x = queue[at]; at++;
            if wanted[x] { goal = x; break; }
            var edge = g.heads[x].outgoing;
            while edge >= 0 {
                let e = g.edges[edge];
                if via[e.dst] == -1 { via[e.dst] = edge; queue.push(e.dst); }
                edge = e.next;
            }
        }
        if goal < 0 { result.clear(); return result, false; }
        wanted[goal] = false; remaining--;
        while via[goal] >= 0 { tree.push(goal); result.push(via[goal]); goal = g.edges[via[goal]].src; }
    }
    return result, true;
}
