import std;
import os;

struct Test {
    name:       const u8[:],
    id:         i64  = 0,
    sandbox_id: i64  = 0,
    seed:       i64  = 1,
    iteration:  i64  = -1,
    selected:   i64  = -1,
    checks:     i64  = 0,
    skipped:    bool = false,
}
fn execute<Body>(t: Test&) -> u8[>..] {
    Body();
    if t.selected >= 0 && t.checks == 0 { return str("no matching case"); }
    return [];
}
fn fail(t, reason: u8[:]) {
    if t.iteration >= 0 { return str("--seed ", t.seed, " --case ", t.iteration, ": ", reason) from execute; }
    return str("failure: ", reason) from execute;
}
fn skip(t, reason: u8[:]) {
    if reason.len == 0 { t.fail("missing skip reason"); }
    t.skipped = true;
    return str(reason) from execute;
}
fn equal(t, actual, expected) {
    if actual != expected { t.fail(str("expected ", expected, ", got ", actual)); }
}
fn truth(t, ok: bool) { if !ok { t.fail("expected true"); } }
fn contains(t, text: u8[:], part: u8[:]) { if find(text, part) < 0 { t.fail(str("missing: ", part)); } }
fn excludes(t, text: u8[:], part: u8[:]) { if find(text, part) >= 0 { t.fail(str("unexpected: ", part)); } }
fn snapshot(t, actual: u8[:], path: u8[:]) {
    var expected: u8[>..] = [];
    if !read_file(path, expected) { t.fail(str("cannot read snapshot: ", path)); }
    if actual != expected {
        var i = 0;
        while i < actual.len && i < expected.len && expected[i] == actual[i] { i++; }
        t.fail(str(path, ": first difference at byte ", i, " (expected ", expected.len, " bytes, got ", actual.len, ")"));
    }
}
fn cases<Body>(t, n: i64) {
    if n <= 0 { t.fail("empty parameter range"); }
    if t.iteration >= 0 { t.fail("nested case ranges are ambiguous"); }
    if t.selected >= n { return; }
    for offset in (if t.selected < 0 { n } else { 1 }) {
        let i = if t.selected < 0 { offset } else { t.selected };
        t.iteration = i;
        t.checks++;
        Body(i);
        t.iteration = -1;
    }
}
fn property<Body>(t, n: i64) {
    t.cases(n) { i =>
        var r = rng { s: ((t.seed as u64) * 11400714819323198485) ^ (i as u64) ^ (0x1e3779b97f4a7c15 as u64) };
        Body(r);
    };
}
// For monotone predicates, find the smallest nonnegative failing value.
fn integer_property<Accept>(t, n: i64, upper: i64) {
    if upper <= 0 { t.fail("expected positive upper bound"); }
    t.property(n) { r =>
        let value = (rand_u64(r) % (upper as u64)) as i64;
        if !Accept(value) {
            var lo = 0; var hi = value;
            while lo < hi {
                let mid = lo + (hi - lo) / 2;
                if Accept(mid) { lo = mid + 1; } else { hi = mid; }
            }
            t.fail(str("counterexample ", value, ", shrunk to ", lo));
        }
    };
}
