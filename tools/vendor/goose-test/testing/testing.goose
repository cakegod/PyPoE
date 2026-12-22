import std;
import os;
import json;

struct Row { label: u8[], message: u8[], skipped: bool, ns: i64 }
struct Test {
    retry:               const u8[:] = "",
    row_filter:          const u8[:] = "",
    fail_fast:           bool        = false,
    strict:              bool        = false,
    seen:                i64         = 0,
    failed:              bool        = false,
    name:                const u8[:],
    id:                  i64      = 0,
    sandbox_id:          i64      = 0,
    seed:                i64      = 1,
    iteration:           i64      = -1,
    selected:            i64      = -1,
    expected_cases:      i64      = -1,
    expected_assertions: i64      = -1,
    assertions:          i64      = 0,
    checks:              i64      = 0,
    skipped:             bool     = false,
    rows:                Row[>..] = [],
}
fn execute<Body>(t: Test&, finalize: bool = true) -> u8[>..] {
    Body();
    if !finalize { return []; }
    if t.iteration < 0 && t.selected < 0 && t.row_filter.len == 0 && t.retry.len == 0 && !t.failed {
        if t.expected_cases >= 0 && t.checks != t.expected_cases { return str("expected ", t.expected_cases, " cases, got ", t.checks); }
        if t.expected_assertions >= 0 && t.assertions != t.expected_assertions { return str("expected ", t.expected_assertions, " assertions, got ", t.assertions); }
    }
    if t.iteration < 0 && (t.selected >= 0 || t.row_filter.len > 0 || t.retry.len > 0) && t.checks == 0 { return str("no matching case"); }
    return [];
}
fn fail(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    if t.iteration >= 0 { return str(file, ":", line, ": --seed ", t.seed, " --case ", t.iteration, ": ", reason) from execute; }
    return str(file, ":", line, ": failure: ", reason) from execute;
}
fn skip(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    if reason.len == 0 { t.fail("missing skip reason", file, line); }
    t.skipped = true;
    return str(reason) from execute;
}
fn record(t: Test&) { if t.strict || t.expected_assertions >= 0 { t.assertions++; } }
// Context values are formatted only on failure, not on the hot path.
fn context<Body>(t, key: u8[:], value) {
    let reason = execute(t, false) { Body(); };
    if reason.len > 0 { return str(reason, "\n", key, " = ", value) from execute; }
}
fn expect_assertions(t, n: i64) {
    if n < 0 || t.expected_assertions >= 0 || t.iteration >= 0 { t.fail("invalid assertion expectation"); }
    t.expected_assertions = n;
}
fn expect_cases(t, n: i64) {
    if n < 0 || t.expected_cases >= 0 || t.iteration >= 0 { t.fail("invalid case expectation"); }
    t.expected_cases = n;
}
fn equal(t, actual, expected, file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if actual != expected { t.fail(str("expected ", expected, ", got ", actual), file, line); }
}
fn truth(t, ok: bool, file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if !ok { t.fail("expected true", file, line); } }
fn contains(t, text: u8[:], part: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if find(text, part) < 0 { t.fail(str("missing: ", part), file, line); } }
fn excludes(t, text: u8[:], part: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if find(text, part) >= 0 { t.fail(str("unexpected: ", part), file, line); } }
fn snapshot(t, actual: u8[:], path: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    var expected: u8[>..] = [];
    if !read_file(path, expected) { t.fail(str("cannot read snapshot: ", path), file, line); }
    compare_bytes(t, actual, expected, path, file, line);
}
fn hex_window(bytes: u8[:], offset: i64) -> u8[>..] {
    let digits = "0123456789abcdef";
    var result: u8[>..] = [];
    for c in bytes[offset..min(bytes.len, offset + 12)] { result.push(' '); result.push(digits[c >> 4]); result.push(digits[c & 15]); }
    if result.len == 0 { result.append(" EOF"); }
    return result;
}
fn compare_bytes(t, actual: u8[:], expected: u8[:], path: u8[:], file: u8[:], line: i64) {
    if actual == expected { return; }
    var i = 0;
    while i < actual.len && i < expected.len && actual[i] == expected[i] { i++; }
    t.fail(str(path, ": first difference at byte ", i, " (expected ", expected.len, " bytes, got ", actual.len, ")\nexpected:", hex_window(expected, i), "\nactual:  ", hex_window(actual, i)), file, line);
}
fn run_row<Body>(t, label: u8[:], numeric: bool) {
    if t.iteration >= 0 { t.fail("nested case ranges are ambiguous"); }
    if label.len == 0 || find(label, "[") >= 0 || find(label, "]") >= 0 { t.fail("invalid case label"); }
    for c in label { if c <= 32 || c > 126 { t.fail("use printable ASCII labels without spaces"); } }
    let i = t.seen; t.seen++;
    if (t.selected >= 0 && t.selected != i) || (t.row_filter.len > 0 && t.row_filter != label) || (t.failed && t.fail_fast) { return; }
    if t.retry.len > 0 && find(t.retry, str("\n", t.name, "[", label, "]\n")) < 0 { return; }
    if !numeric { for row in t.rows { if row.label == label { t.fail(str("duplicate case: ", label)); } } }
    t.iteration = i; t.checks++;
    let before = t.assertions;
    let start = clock_ns();
    var message = execute(t) { Body(); };
    if t.strict && t.skipped { message.append(" (unexpected skip)"); t.skipped = false; }
    if t.strict && message.len == 0 && before == t.assertions { message = str("no assertions"); }
    t.rows.push(Row { str(label), copy(message), t.skipped, clock_ns() - start });
    if message.len > 0 && !t.skipped { t.failed = true; }
    t.skipped = false; t.iteration = -1;
}
fn named<Body>(t, label: u8[:]) { t.run_row(label, false) { Body(); }; }
fn cases<Body>(t, n: i64) {
    if n <= 0 { t.fail("empty parameter range"); }
    if t.seen > 0 { t.fail("use distinct named labels for multiple tables"); }
    if t.selected >= n { return; }
    if t.selected >= 0 { t.seen = t.selected; }
    for offset in (if t.selected < 0 { n } else { 1 }) {
        let i = t.seen;
        t.run_row(str(i), true) { Body(i); };
        if t.fail_fast && t.failed { break; }
    }
}
fn each_case<Body>(t, items) { t.cases(items.len) { i => Body(items[i]); }; }
fn generated<Body>(t, n: i64) {
    if t.row_filter.len > 0 { t.fail("use --case for generated properties"); }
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
    t.generated(n) { i =>
        var r = rng { s: ((t.seed as u64) * 11400714819323198485) ^ (i as u64) ^ (0x1e3779b97f4a7c15 as u64) };
        Body(r);
    };
}
// For monotone predicates, find the smallest nonnegative failing value.
fn integer_property<Accept>(t, n: i64, upper: i64) {
    if upper <= 0 { t.fail("expected positive upper bound"); }
    t.property(n) { r =>
        let value = (rand_u64(r) % (upper as u64)) as i64;
        record(t);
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
fn not_equal(t, actual, expected, file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if actual == expected { t.fail("unexpected equality", file, line); } }
fn empty(t, value, file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if value.len != 0 { t.fail("expected empty value", file, line); } }
fn nonempty(t, value, file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if value.len == 0 { t.fail("expected nonempty value", file, line); } }
fn starts_with(t, value: u8[:], part: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if !starts_with(value, part) { t.fail("missing prefix", file, line); } }
fn ends_with(t, value: u8[:], part: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if !ends_with(value, part) { t.fail("missing suffix", file, line); } }
fn approx(t, actual: f64, expected: f64, tolerance: f64, file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if !(tolerance >= 0.0 && tolerance <= 1.7976931348623157e308 && abs(actual - expected) <= tolerance) { t.fail("outside absolute tolerance", file, line); } }
fn exists(t, path: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if !file_exists(path) && !is_dir(path) { t.fail("path not found", file, line); } }
fn absent(t, path: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); if file_exists(path) || is_dir(path) { t.fail("path exists", file, line); } }
fn file_equal(t, path: u8[:], expected: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    var actual: u8[>..] = [];
    if !read_file(path, actual) { t.fail(str("cannot read file: ", path), file, line); }
    compare_bytes(t, actual, expected, path, file, line);
}
fn unchanged(t, path: u8[:], expected: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { t.file_equal(path, expected, file, line); }
fn bytes_equal(t, actual: u8[:], expected: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) { record(t); compare_bytes(t, actual, expected, "bytes", file, line); }
// Object order is irrelevant; arrays and numeric variants are exact.
recursive fn same_json(a: json::Node&, b: json::Node&, depth: i64) -> bool {
    if depth > 256 { return false; }
    match a.val {
        Obj x => {
            match b.val { Obj y => { if x.count != y.count { return false; } }, _ => { return false; }, }
            var child = a.first;
            while child {
                let other = json::member(b, child.key);
                // Every sibling has a distinct successor link (including the unique tail).
                let first = json::member(a, child.key);
                if !first || !other || first.next != child.next || !same_json(child, other, depth + 1) { return false; }
                child .= child.next;
            }
            return true;
        },
        Arr x => {
            var left = a.first; var right = b.first;
            match b.val { Arr y => { if x.count != y.count { return false; } }, _ => { return false; }, }
            while left && right {
                if !same_json(left, right, depth + 1) { return false; }
                left .= left.next; right .= right.next;
            }
            return !left && !right;
        },
        Str x => { match b.val { Str y => { return x.s == y.s; }, _ => { return false; }, } },
        _ => { return a.val == b.val; },
    }
}
fn json_equal(t, actual: u8[:], expected: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    var ad: json::Node[>..] = []; var ab: u8[>..] = [];
    var bd: json::Node[>..] = []; var bb: u8[>..] = [];
    let a, ae = json::parse(actual, ad, ab); let b, be = json::parse(expected, bd, bb);
    if !a || !b { t.fail(str("invalid JSON: ", ae, be), file, line); return; }
    if !same_json(a, b, 0) { t.fail("JSON differs or exceeds depth 256", file, line); }
}
// Delete chunks, then individual bytes. The budget bounds expensive predicates.
// This also works for non-monotone parsers. Never report a passing candidate.
fn check_bytes<Accept>(t, input: u8[:], budget: i64 = 256, file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if budget < 0 { t.fail("invalid shrink budget", file, line); }
    if Accept(input) { return; }
    var best = str(input);
    var size = best.len;
    var remaining = budget;
    while size > 0 && remaining > 0 {
        var start = 0;
        while start + size <= best.len && remaining > 0 {
            let candidate = str(best[..start], best[start + size..]);
            remaining--;
            if !Accept(candidate) { best = copy(candidate); } else { start += if size == 1 { 1 } else { size }; }
        }
        size /= 2;
    }
    t.fail(str("counterexample ", input.len, " bytes, shrunk to ", best.len, " bytes: ", best), file, line);
}
