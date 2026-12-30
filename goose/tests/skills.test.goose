import std;
import os;
import dictionary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing;
import .skills_helpers;

fn skills_core(t: Test&) {
    let actions = [5, -1, 8, 2];
    let commandable = [false, false, true, false, false, true, false, false, false];
    for expected, j in [-1, 5, 2, -1] {
        let actual = command_action(actions, j - 1) { id => commandable[id] };
        t.equal(actual, expected);
    }
    var idx = game::RowLinks {};
    idx.init(3, 5);
    for owner, i in [2, 0, 2, 1, 0] { idx.add(owner, i); }
    var found: i64[>..] = [];
    idx.rows(2) { row => found.push(row); };
    t.equal(found.len, 2);
    t.equal(found[0], 0);
    t.equal(found[1], 2);
    var absent = 0;
    idx.rows(-1) { row => absent++; };
    t.equal(absent, 0);
    var levels = GemAxis {};
    t.check(levels.put(3, 0));
    t.check(levels.put(1, 1));
    t.equal(levels.consecutive(), 1);
    t.check(!levels.put(3, 2));
    t.check(!levels.put(0, 2));
    t.check(levels.put(2, 2));
    t.equal(levels.consecutive(), 3);
    t.equal(levels.get(3), 0);
    t.equal(gem_limit(19, true), 1);
    t.equal(gem_limit(20, true), 20);
    t.equal(gem_limit(40, false), 20);
    t.equal(gem_limit(0, true), 0);
}

fn local_client(t: Test&) {
    var roots: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 {
        t.omit(Omit.Skip, "set PYPOE_TEST_POE2_CLIENT to newline-separated PoE 2 client directories for external root checks");
    }
    var count = 0;
    for line in split(roots, '\n') {
        let root = trim(line);
        if root.len == 0 { continue; }
        local_client(t, root);
        count++;
    }
    if count == 0 { t.omit(Omit.Skip, "no root paths in PYPOE_TEST_POE2_CLIENT"); }
}
