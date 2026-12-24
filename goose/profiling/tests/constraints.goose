import game from "../../game";
import profiling from "..";
import testing from "../../../tools/vendor/goose-test/testing";
import std;

fn test_minimal_conflict(t: Test&) {
    var p = profiling::Conditions {};
    t.truth(p.read_conditions("Wand\n!Wand Weapon\n!Weapon !Life\nLife\nUnrelated\n"));
    t.is_false(p.solve()); p.minimize();
    for i in 4 { t.truth(p.active[i]); p.active[i] = false; t.truth(p.solve()); p.active[i] = true; }
    t.is_false(p.active[4]);
}
fn test_split_and_backtrack(t: Test&) {
    var p = profiling::Conditions {};
    t.truth(p.read_conditions("a b\n!a b\n!a !b\n")); t.truth(p.solve());
    t.equal(p.assignment[1], -1); t.equal(p.assignment[2], 1);
    var bad = profiling::Conditions {}; t.is_false(bad.read_conditions("!!broken"));
}
