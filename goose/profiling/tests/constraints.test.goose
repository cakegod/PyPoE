import game from "../../game";
import profiling from "..";
import testing;
import std;

fn minimal_conflict(t: Test&) {
    var p = profiling::Conditions {};
    t.check(p.read_conditions("Wand\n!Wand Weapon\n!Weapon !Life\nLife\nUnrelated\n"));
    t.check(!(p.solve())); p.minimize();
    for i in 4 { t.check(p.active[i]); p.active[i] = false; t.check(p.solve()); p.active[i] = true; }
    t.check(!(p.active[4]));
}
fn split_and_backtrack(t: Test&) {
    var p = profiling::Conditions {};
    t.check(p.read_conditions("a b\n!a b\n!a !b\n")); t.check(p.solve());
    t.equal(p.assignment[1], -1); t.equal(p.assignment[2], 1);
    var bad = profiling::Conditions {}; t.check(!(bad.read_conditions("!!broken")));
}
