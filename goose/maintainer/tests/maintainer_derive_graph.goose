import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_rooted_diamond(t: Test&) {
    // Two roots sharing a downstream diamond. 0→2 has parallel source
    // occurrences; that alone must not create another vertex path.
    let arcs = [maintainer::DeriveArc { 0, 2, 100 }, maintainer::DeriveArc { 0, 2, 101 },
          maintainer::DeriveArc { 1, 3, 200 }, maintainer::DeriveArc { 2, 4, 300 },
          maintainer::DeriveArc { 3, 4, 400 }, maintainer::DeriveArc { 4, 5, 500 },
          maintainer::DeriveArc { 4, 6, 600 }, maintainer::DeriveArc { 6, 4, 601 }];
    t.truth(maintainer::with_derive_graph(8, arcs, maintainer::DeriveMode.Directed) { g =>
        var paths = maintainer::DerivedPaths {};
        t.truth(maintainer::derive_rooted(g, [0 as i32, 1, 1], paths));
        let states = paths.states[..];
        t.equal(states.map() { it.distance }, [0 as i32, 0, 1, 1, 2, 3, 3, -1]);
        t.equal(states.map() { it.paths }, [1 as u8, 1, 1, 1, 2, 2, 2, 0]);
        t.truth(maintainer::derive_cycle(g, paths));
        var predecessors: i32[>..] = [];
        t.truth(maintainer::derive_predecessors(g, paths, 2) { step => predecessors.push(maintainer::derive_arc(g, step).witness); });
        t.equal(predecessors[..], [100 as i32, 101]);
        let marks = [false, false, true, true, false, false, false, false];
        var summary: maintainer::DerivedMark[>..] = [];
        t.truth(maintainer::derive_marked(g, paths, marks, summary));
        t.equal(summary[4].count, 2 as u8); t.is_false(summary[4].unmarked);
        t.equal(summary[5].count, 2 as u8); t.equal(summary[2].count, 0 as u8); t.truth(summary[2].unmarked);
        var calls = 0;
        t.equal(maintainer::with_derive_nearest(g, paths, marks, 5, 100) { candidates, via, unmarked =>
            calls++; t.is_false(unmarked); t.equal(candidates, [2 as i32, 3]);
            t.equal(maintainer::derive_arc(g, via[2]), maintainer::DeriveArc { 2, 4, 300 });
            t.equal(maintainer::derive_arc(g, via[3]), maintainer::DeriveArc { 3, 4, 400 });
            t.equal(maintainer::derive_arc(g, via[4]), maintainer::DeriveArc { 4, 5, 500 }); true
        }, maintainer::DeriveStatus.Complete);
        t.equal(maintainer::with_derive_nearest(g, paths, marks, 5, 1) { c, v, u => calls++; true }, maintainer::DeriveStatus.Limited);
        t.equal(maintainer::with_derive_nearest(g, paths, marks, 7, 100) { c, v, u => calls++; true }, maintainer::DeriveStatus.Disconnected);
        t.equal(calls, 1);
        // Same mark on distinct shortest paths remains one candidate; no mark
        // on a second root path is a distinct, unresolved possibility.
        var mixed: maintainer::DerivedMark[>..] = [];
        t.truth(maintainer::derive_marked(g, paths, [false, false, true, false, false, false, false, false], mixed));
        t.equal(mixed[4], maintainer::DerivedMark { 2, 1, true });
        t.equal(mixed[5], maintainer::DerivedMark { 2, 1, true });
        var both: maintainer::DerivedMark[>..] = [];
        t.truth(maintainer::derive_marked(g, paths, [false, false, true, true, true, false, false, false], both));
        t.equal(both[5], maintainer::DerivedMark { 4, 1, false }); true
    });
}
fn test_undirected(t: Test&) {
    let arcs = [maintainer::DeriveArc { 1, 0, 1 }, maintainer::DeriveArc { 0, 1, 2 }, maintainer::DeriveArc { 2, 1, 3 },
          maintainer::DeriveArc { 2, 3, 4 }, maintainer::DeriveArc { 3, 4, 5 }, maintainer::DeriveArc { 4, 3, 6 }];
    t.truth(maintainer::with_derive_graph(6, arcs, maintainer::DeriveMode.Undirected) { g =>
        var paths = maintainer::DerivedPaths {};
        t.truth(maintainer::derive_rooted(g, [0 as i32, 4], paths));
        t.equal(paths.states.map() { it.distance }, [0 as i32, 1, 2, 1, 0, -1]);
        t.equal(paths.states[1].paths, 1 as u8); t.equal(paths.states[2].paths, 2 as u8);
        t.equal(maintainer::derive_arc(g, paths.states[1].step), maintainer::DeriveArc { 0, 1, 1 });
        t.is_false(maintainer::derive_cycle(g, paths));
        // A path through only one root is not the only shortest path from
        // this caller-supplied root set.
        var summary: maintainer::DerivedMark[>..] = [];
        t.truth(maintainer::derive_marked(g, paths, [false, true, false, true, false, false], summary));
        t.equal(summary[2].count, 2 as u8); t.is_false(summary[2].unmarked); true
    });
    let cycle = [maintainer::DeriveArc { 0, 1, 0 }, maintainer::DeriveArc { 1, 2, 1 }, maintainer::DeriveArc { 0, 2, 2 }];
    t.truth(maintainer::with_derive_graph(3, cycle, maintainer::DeriveMode.Undirected) { g =>
        var paths = maintainer::DerivedPaths {}; t.truth(maintainer::derive_rooted(g, [0 as i32], paths));
        t.truth(maintainer::derive_cycle(g, paths)); true
    });
}
fn test_reject(t: Test&) {
    var calls = 0;
    for arcs in [[maintainer::DeriveArc { -1, 0, 0 }], [maintainer::DeriveArc { 0, 2, 0 }], [maintainer::DeriveArc { 0, 0, -1 }]] {
        t.is_false(maintainer::with_derive_graph(2, arcs, maintainer::DeriveMode.Directed) { g => calls++; true });
    }
    t.is_false(maintainer::with_derive_graph(2, [maintainer::DeriveArc { 0, 1, 0 }], maintainer::DeriveMode.Directed, maintainer::DeriveBudget { 1, 1 }) { g => calls++; true });
    t.equal(calls, 0);
    t.truth(maintainer::with_derive_graph(2, [maintainer::DeriveArc { 0, 0, 0 }], maintainer::DeriveMode.Directed) { g =>
        var paths = maintainer::DerivedPaths {};
        t.is_false(maintainer::derive_rooted(g, [2 as i32], paths)); t.equal(paths.states.len, 0);
        t.truth(maintainer::derive_rooted(g, [0 as i32], paths)); t.truth(maintainer::derive_cycle(g, paths));
        t.equal(paths.states[0].paths, 1 as u8); true
    });
}

fn test_lineage_generic(t: Test&) {
    // Independent dependency domain: each source-local record can have many
    // raw observations. Explicit boundary cuts and unresolved raw outcomes
    // must not disappear into an optimistic complete report.
    let rows = str(maintainer::topology_rows_header,
          "0\tr0/pool\tTask:A\tpool\tPool:One\t\traw\n",
          "0\tr1/pool\tTask:B\tpool\tPool:One\t\traw\n",
          "0\tr2/pool\tTask:C\tpool\tPool:One\t\traw\n",
          "0\tr3/pool\tTask:D\tpool\tPool:Other\t\traw\n",
          "1\tr0/pool\tTask:WrongSource\tpool\tPool:One\t\traw\n",
          "0\tr4/pool\tTask:E\tpool\t=null\t\tunresolved\n",
          "0\tr0/start\tTask:A\tentry\t=true\t\traw\n",
          "0\tr1/checkpoint\tTask:B\tcheckpoint\t=true\t\traw\n",
          "0\tr2/checkpoint\tTask:C\tcheckpoint\t=null\t\tunresolved\n",
          "0\tr1/entry\tTask:B\tentry\t=null\t\tunresolved\n",
          "0\tr0/edges/0\tTask:A\tcontains\tTask:B\t\traw\n",
          "0\tr0/edges/1\tTask:A\tcontains\tTask:B\t\traw\n",
          "0\tr1/edges/0\tTask:B\tcontains\tTask:C\t\traw\n",
          "0\tr1/edges/1\tTask:B\tcontains\tTask:D\t\traw\n",
          "0\tr2/edges/0\tTask:C\tcontains\t=9\t\tunresolved\n",
          "0\tr2/edges/1\tTask:C\tcontains\t=[]\t\traw\n",
          "0\tr3/edges/0\tTask:D\tcontains\tTask:A\t\traw\n",
          "0\tr2/noedge\tTask:C\tderives\tTask:A\t\traw\n");
    let selector = maintainer::DeriveLineageSelector { source: 0, kind: "Task:",
           membership: maintainer::LineagePredicate { "pool", "Pool:One" },
           root: maintainer::LineagePredicate { "entry", "=true" }, mark: maintainer::LineagePredicate { "checkpoint", "=true" }, edge: "contains", .. };
    t.truth(maintainer::with_lineage_graph(rows, selector) { g, selected =>
        t.equal(selected.nodes.len, 3); for entity, i in ["Task:A", "Task:B", "Task:C"] { t.equal(selected.nodes[i].entity, entity); }
        t.equal(selected.unresolved_member, 1); t.equal(selected.unresolved_root, 1); t.equal(selected.unresolved_mark, 1);
        t.equal(selected.unresolved_edge, 1); t.equal(selected.boundary_edges, 2);
        t.equal(g.arcs.len, 3); t.truth(starts_with(selected.witnesses[1], "0\tr0/edges/1\t"));
        t.truth(starts_with(selected.nodes[0].root, "0\tr0/start\t")); t.truth(starts_with(selected.nodes[1].mark, "0\tr1/checkpoint\t"));
        var paths = maintainer::DerivedPaths {}; t.truth(maintainer::derive_rooted(g, selected.roots, paths));
        t.equal(paths.states.map() { it.paths }, [1 as u8, 1, 1]);
        var summary: maintainer::DerivedMark[>..] = []; t.truth(maintainer::derive_marked(g, paths, selected.marks, summary));
        t.equal(summary[2], maintainer::DerivedMark { 1, 1, false }); true
    });
    var calls = 0;
    t.is_false(maintainer::with_lineage_graph(rows, selector, maintainer::DeriveBudget { 2, 10 }) { g, s => calls++; true });
    t.is_false(maintainer::with_lineage_graph(rows, selector, maintainer::DeriveBudget { 5, 2 }) { g, s => calls++; true });
    t.is_false(maintainer::with_lineage_graph(str(rows, "broken"), selector) { g, s => calls++; true }); t.equal(calls, 0);
}
fn test_lineage_official(t: Test&) {
    let raw = "{\"tree\":\"Default\",\"classes\":[{\"ascendancies\":[{\"id\":\"A\"}]}],\"nodes\":{\"root\":{\"in\":[],\"out\":[\"1\"]},\"1\":{\"skill\":1,\"id\":\"root\",\"ascendancyId\":\"A\",\"isAscendancyStart\":true,\"out\":[\"2\"],\"in\":[\"root\"]},\"2\":{\"skill\":2,\"id\":\"n2\",\"name\":\"Same name\",\"ascendancyId\":\"A\",\"isNotable\":true,\"out\":[\"3\"],\"in\":[\"1\"]},\"3\":{\"skill\":3,\"id\":\"n3\",\"name\":\"Same name\",\"ascendancyId\":\"A\",\"isNotable\":true,\"out\":[],\"in\":[\"2\"]}},\"skillOverrides\":{}}";
    let digest = source::sha256_hex(raw); let c = maintainer::OfficialTreeCapture { "1a72b08b75823aae3110523a81f164a99511e7e7", digest };
    t.truth(maintainer::with_official_tree(c, raw) { sources, rows =>
        let selector = maintainer::DeriveLineageSelector { 0, "TreeNode:", maintainer::LineagePredicate { "ascendancyId", "TreeAscendancy:A" },
               maintainer::LineagePredicate { "isAscendancyStart", "=true" }, maintainer::LineagePredicate { "isNotable", "=true" }, "out", .. };
        t.truth(maintainer::with_lineage_graph(rows, selector) { g, selection =>
            t.equal(selection.nodes.len, 3); t.equal(g.arcs.len, 2); t.equal(selection.roots.len, 1); t.equal(selection.boundary_edges, 1);
            var p = maintainer::DerivedPaths {}; t.truth(maintainer::derive_rooted(g, selection.roots, p));
            t.equal(p.states.map() { it.distance }, [0 as i32, 1, 2]);
            var mark: maintainer::DerivedMark[>..] = []; t.truth(maintainer::derive_marked(g, p, selection.marks, mark));
            t.equal(mark[2], maintainer::DerivedMark { 1, 1, false }); t.truth(maintainer::derive_arc(g, p.states[2].step).witness >= 0); true
        }); true
    });
}
