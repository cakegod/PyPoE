import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_graph(t: Test&) {
    var g = profiling::Graph {};
    g.table(2);
    g.table(0);
    g.table(2);
    g.relation(0, 2, 4);
    g.add(0, 1, 0);
    g.add(0, 1, 2);
    g.add(1, 1, 0);
    g.relation(2, 0, 1);
    g.add(1, 0, 0);
    g.relation(0, 0, 3);
    g.add(1, 1, 0);
    t.truth(g.valid());
    t.equal(g.owner(3), 2);
    var elements: i32[>..] = [];
    g.each(0, false) { e => elements.push(e.element); };
    t.equal(elements.len, 2);
    t.equal(elements[0], 2);
    t.equal(elements[1], 0);
    var count = 0;
    g.each(3, true) { e => count++; };
    t.equal(count, 3);
    var reached: i64[>..] = [];
    g.impact(0, 5) { node, depth => reached.push(node * 10 + depth); };
    t.equal(reached.len, 2);
    t.equal(reached[0], 31);
    t.equal(reached[1], 12);
    g.impact(0, 1) { node, depth => reached.push(node); };
    t.equal(reached.len, 3);
    var indirect = 0;
    g.impact_many([0, 0, 1], 2) { node, depth, via =>
        indirect++; t.equal(node, 3); t.equal(depth, 1); t.equal(via, 0);
    };
    t.equal(indirect, 1);
    g.heads[3].incoming = -1;
    t.is_false(g.valid());
}

fn test_review_dependencies(t: Test&) {
    var g = profiling::Graph {};
    g.table(3); g.table(0); g.table(2);
    g.relation(0, 2, 1);
    g.add(0, 1, 0); g.add(0, 1, 1); g.add(2, 0, 0);
    g.relation(0, 2, 2);
    g.relation(2, 0, 0);
    g.add(1, 0, 0);
    let evidence = g.dependencies();
    t.equal(evidence.len, 3);
    t.equal(evidence[0].occurrences, 3);
    t.equal(evidence[0].sources, 2);
    t.equal(evidence[0].first, 0);
    t.equal(evidence[1].first, -1);
    t.equal(evidence[1].sources, 0);
    t.equal(evidence[2].first, 3);
}

fn test_review_neighborhood(t: Test&) {
    var g = profiling::Graph {};
    g.table(4); g.relation(0, 0, 0);
    g.add(0, 1, 0); g.add(0, 1, 1); g.add(1, 1, 0); g.add(2, 0, 0); g.add(2, 3, 0);
    let roots: i32[2] = [0, 1];
    var count = 0;
    g.neighborhood(roots) { edge =>
        t.is_false(edge.dst == 3); count++;
    };
    t.equal(count, 4);
}
