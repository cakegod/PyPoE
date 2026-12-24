import profiling from "..";
import game from "../../game";
import testing from "../../../tools/vendor/goose-test/testing";
import std;

fn test_frontier(t: Test&) {
    var g = profiling::Graph {}; g.table(6); g.relation(0, 0, 0);
    g.add(0, 1, 0); g.add(1, 5, 0); g.add(0, 2, 0); g.add(2, 3, 0); g.add(3, 5, 0); g.add(2, 0, 0);
    var visits: profiling::Visit[>..] = [];
    let hits = g.frontier(0, 5, [false, true, false, false, false, false], visits);
    t.equal(hits.len, 2); t.equal(visits[hits[0]].steps, 2); t.equal(visits[hits[0]].weight, 1);
    t.equal(visits[hits[1]].steps, 3); t.equal(visits[hits[1]].weight, 0);
    var other: profiling::Visit[>..] = [];
    let only = g.frontier(0, 5, [false; 6], other); t.equal(only.len, 1);
}
fn test_shared_branches(t: Test&) {
    var g = profiling::Graph {}; g.table(6); g.relation(0, 0, 0);
    g.add(0, 1, 0); g.add(1, 2, 0); g.add(2, 3, 0); g.add(2, 4, 0);
    let tree, ok = g.connect_targets([0, 3, 4, 3]); t.truth(ok); t.equal(tree.len, 4);
    let no, found = g.connect_targets([0, 3, 5]); t.is_false(found); t.equal(no.len, 0);
}
fn test_same_distance(t: Test&) {
    var g = profiling::Graph {}; g.table(4); g.relation(0, 0, 0);
    g.add(0, 1, 0); g.add(0, 2, 0); g.add(1, 3, 0); g.add(2, 3, 0);
    var visits: profiling::Visit[>..] = [];
    let choices = g.frontier(0, 3, [false, false, true, false], visits);
    t.equal(choices.len, 1); t.equal(visits[choices[0]].weight, 0);
}
