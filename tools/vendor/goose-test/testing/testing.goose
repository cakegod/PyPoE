import std;
import dictionary;
import os;
import json;

enum RowId { Named { label: u8[] }, Number { value: i64 } }
enum Outcome { Pass, Skip { message: u8[] }, Fail { message: u8[] } }
struct Row { id: RowId.., outcome: Outcome.., ns: i64 = 0 }
struct RetryCase { seed: i64, index: i64 }
root struct Test {
    labels:              dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    retries:             dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    prior:               RetryCase[>..]                = [],
    verified:            RetryCase[>..]                = [],
    timed:               bool                          = false,
    in_generated:        bool                          = false,
    case_start:          i64                           = 0,
    callbacks:           i64                           = 0,
    incomplete:          bool                          = false,
    retry:               const u8[:]                   = "",
    row_filter:          const u8[:]                   = "",
    fail_fast:           bool                          = false,
    strict:              bool                          = false,
    seen:                i64                           = 0,
    failed:              bool                          = false,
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
    if t.callbacks > 0 || t.iteration >= 0 {
        t.incomplete = true;
        if t.iteration >= 0 {
            if t.checks > 0 { t.checks--; }
            return str("incomplete case ", t.iteration, ": return escaped the callback");
        }
        return str("incomplete callback: return escaped the callback");
    }
    if t.iteration < 0 && t.selected < 0 && t.row_filter.len == 0 && t.retry.len == 0 && !t.failed {
        if t.expected_cases >= 0 && t.checks != t.expected_cases { return str("expected ", t.expected_cases, " cases, got ", t.checks); }
        if t.expected_assertions >= 0 && t.assertions != t.expected_assertions { return str("expected ", t.expected_assertions, " assertions, got ", t.assertions); }
    }
    if t.iteration < 0 && (t.selected >= 0 || t.row_filter.len > 0 || t.retry.len > 0) && t.checks == 0 && t.verified.len == 0 { return str("no matching case"); }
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
    t.callbacks++;
    let reason = execute(t, false) { Body(); };
    t.callbacks--;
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
fn row_label(row: Row&) -> u8[>..] {
    match row.id {
        Named named => { return str(named.label); },
        Number number => { return str(number.value); },
    }
}
fn row_bad(row: Row&) -> bool {
    match row.outcome { Fail => { return true; }, _ => { return false; }, }
}
fn row_skipped(row: Row&) -> bool {
    match row.outcome { Skip => { return true; }, _ => { return false; }, }
}
fn row_message(row: Row&) -> const u8[:] {
    match row.outcome {
        Skip &skipped => { return skipped.message; },
        Fail &failed => { return failed.message; },
        _ => { return ""; },
    }
}
fn generated_label(seed: i64, index: i64) -> u8[>..] { return str("seed=", seed, ",case=", index); }
fn require_iteration_assertion(t: Test&, before: i64) {
    if t.strict && before == t.assertions { return "no assertions" from execute; }
}
fn run_row<Body>(t, label: u8[:], number: i64, numeric: bool) {
    if t.iteration >= 0 { t.fail("nested case ranges are ambiguous"); }
    if !numeric {
        if label.len == 0 || find(label, "[") >= 0 || find(label, "]") >= 0 { t.fail("invalid case label"); }
        for c in label { if c <= 32 || c > 126 { t.fail("use printable ASCII labels without spaces"); } }
    }
    let i = t.seen; t.seen++;
    var allowed = t.selected < 0 || t.selected == i;
    if allowed && t.row_filter.len > 0 {
        allowed = if numeric { t.row_filter == str(number) } else { t.row_filter == label };
    }
    if !allowed || (t.failed && t.fail_fast) { return; }
    if t.retry.len > 0 {
        let retry_label = if numeric { str(number) } else { str(label) };
        if !t.retries.contains(retry_label) { return; }
    }
    if !numeric && t.labels.contains(label) { t.fail(str("duplicate case: ", label)); }
    t.iteration = i; t.checks++;
    let before = t.assertions;
    let start = if t.timed { clock_ns() } else { 0 };
    t.callbacks++;
    var message = execute(t, false) { Body(); };
    t.callbacks--;
    if t.strict && t.skipped { message.append(" (unexpected skip)"); t.skipped = false; }
    if t.strict && message.len == 0 && before == t.assertions { message = str("no assertions"); }
    let ns = if t.timed { clock_ns() - start } else { 0 };
    if numeric {
        if t.skipped { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Skip { message: copy(message) }, ns: ns }); }
        else if message.len > 0 { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Fail { message: copy(message) }, ns: ns }); }
        else { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Pass, ns: ns }); }
    } else if t.skipped {
        let row .= t.rows.push(Row { id: RowId.Named { label: str(label) }, outcome: Outcome.Skip { message: copy(message) }, ns: ns });
        match row.id { Named &named => { t.labels.insert(named.label, true); }, _ => {}, }
    } else if message.len > 0 {
        let row .= t.rows.push(Row { id: RowId.Named { label: str(label) }, outcome: Outcome.Fail { message: copy(message) }, ns: ns });
        match row.id { Named &named => { t.labels.insert(named.label, true); }, _ => {}, }
    } else {
        let row .= t.rows.push(Row { id: RowId.Named { label: str(label) }, outcome: Outcome.Pass, ns: ns });
        match row.id { Named &named => { t.labels.insert(named.label, true); }, _ => {}, }
    }
    if message.len > 0 && !t.skipped { t.failed = true; }
    t.skipped = false; t.iteration = -1;
}
fn named<Body>(t, label: u8[:]) { t.run_row(label, -1, false) { Body(); }; }
fn cases<Body>(t, n: i64) {
    if n <= 0 { t.fail("empty parameter range"); }
    if t.seen > 0 { t.fail("use distinct named labels for multiple tables"); }
    if t.selected >= n { return; }
    if t.selected >= 0 { t.seen = t.selected; }
    for offset in (if t.selected < 0 { n } else { 1 }) {
        let i = t.seen;
        t.run_row("", i, true) { Body(i); };
        if t.fail_fast && t.failed { break; }
    }
}
fn each_case<Body>(t, items) { t.cases(items.len) { i => Body(items[i]); }; }
fn generated<Body>(t, n: i64) {
    if t.row_filter.len > 0 { t.fail("use --case for generated properties"); }
    if n <= 0 { t.fail("empty parameter range"); }
    if t.iteration >= 0 { t.fail("nested case ranges are ambiguous"); }
    if t.timed { t.case_start = clock_ns(); }
    if t.selected >= 0 {
        if t.selected >= n { return; }
        t.iteration = t.selected; t.checks++;
        let before = t.assertions;
        t.in_generated = true;
        Body(t.selected);
        require_iteration_assertion(t, before);
        t.in_generated = false;
        t.iteration = -1;
        t.verified.push(RetryCase { t.seed, t.selected });
        return;
    }
    if t.retry.len > 0 {
        if t.prior.len == 0 { return; }
        for retry in t.prior {
            if retry.seed < 0 || retry.index < 0 { continue; }
            if retry.index >= n {
                t.verified.push(RetryCase { retry.seed, retry.index });
                continue;
            }
            let previous = t.seed; t.seed = retry.seed;
            t.iteration = retry.index; t.checks++;
            let before = t.assertions;
            t.in_generated = true;
            Body(retry.index);
            require_iteration_assertion(t, before);
            t.in_generated = false;
            t.iteration = -1;
            t.seed = previous;
            t.verified.push(RetryCase { retry.seed, retry.index });
        }
        return;
    }
    t.in_generated = true;
    for i in n {
        t.iteration = i; t.checks++;
        let before = t.assertions;
        Body(i);
        require_iteration_assertion(t, before);
        t.iteration = -1;
    }
    t.in_generated = false;
    for retry in t.prior {
        if retry.seed == t.seed && retry.index >= 0 { t.verified.push(RetryCase { retry.seed, retry.index }); }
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
// Object order is irrelevant, arrays are ordered, and numbers compare by exact
// JSON token: 1, 1.0 and 1e0 differ. Use numeric assertions for tolerance.
recursive fn gt_same_json(a: json::Node&, b: json::Node&, depth: i64) -> bool {
    if depth > 256 { return false; }
    match a.val {
        Obj x => {
            match b.val { Obj y => { if x.count != y.count { return false; } }, _ => { return false; }, }
            var child = a.first;
            while child {
                let other = json::member(b, child.key);
                // Every sibling has a distinct successor link (including the unique tail).
                let first = json::member(a, child.key);
                if !first || !other || first.next != child.next || !gt_same_json(child, other, depth + 1) { return false; }
                child .= child.next;
            }
            return true;
        },
        Arr x => {
            var left = a.first; var right = b.first;
            match b.val { Arr y => { if x.count != y.count { return false; } }, _ => { return false; }, }
            while left && right {
                if !gt_same_json(left, right, depth + 1) { return false; }
                left .= left.next; right .= right.next;
            }
            return !left && !right;
        },
        Str x => { match b.val { Str y => { return x.s == y.s; }, _ => { return false; }, } },
        _ => { return a.val == b.val; },
    }
}
// Tag strings and numeric tokens before parsing so distinct number spellings
// cannot collapse to one floating-point value. Number syntax is validated here
// because the parser later sees quoted tokens. Returns an error message instead
// of tokens when a number is malformed.
fn tokenize_json(text: u8[:]) -> bool, u8[>..] {
    var out: u8[>..] = [];
    var i = 0;
    while i < text.len {
        let c = text[i];
        if c == '"' {
            out.append("\"s"); i++;
            while i < text.len {
                let ch = text[i]; i++; out.push(ch);
                if ch == '"' { break; }
                if ch == '\\' && i < text.len { out.push(text[i]); i++; }
            }
        } else if c == '-' || (c >= '0' && c <= '9') {
            let start = i;
            if c == '-' { i++; }
            if i >= text.len || text[i] < '0' || text[i] > '9' { return false, str("json: invalid number at byte ", start); }
            if text[i] == '0' {
                i++;
                if i < text.len && text[i] >= '0' && text[i] <= '9' { return false, str("json: invalid number at byte ", start); }
            } else {
                while i < text.len && text[i] >= '0' && text[i] <= '9' { i++; }
            }
            if i < text.len && text[i] == '.' {
                i++;
                if i >= text.len || text[i] < '0' || text[i] > '9' { return false, str("json: invalid number at byte ", start); }
                while i < text.len && text[i] >= '0' && text[i] <= '9' { i++; }
            }
            if i < text.len && (text[i] == 'e' || text[i] == 'E') {
                i++;
                if i < text.len && (text[i] == '+' || text[i] == '-') { i++; }
                if i >= text.len || text[i] < '0' || text[i] > '9' { return false, str("json: invalid number at byte ", start); }
                while i < text.len && text[i] >= '0' && text[i] <= '9' { i++; }
            }
            if i < text.len {
                let next = text[i];
                if !(next == ' ' || next == '\n' || next == '\r' || next == '\t' || next == ',' || next == ']' || next == '}') {
                    return false, str("json: invalid number at byte ", start);
                }
            }
            var look = i;
            while look < text.len && (text[look] == ' ' || text[look] == '\n' || text[look] == '\r' || text[look] == '\t') { look++; }
            if look < text.len && text[look] == ':' { return false, str("json: invalid number at byte ", start); }
            out.append("\"n"); out.append(text[start..i]); out.push('"');
        } else { out.push(c); i++; }
    }
    return true, out;
}
fn json_equal(t, actual: u8[:], expected: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    let left_ok, left_tokens = tokenize_json(actual);
    if !left_ok { t.fail(str("invalid JSON: ", left_tokens), file, line); return; }
    let right_ok, right_tokens = tokenize_json(expected);
    if !right_ok { t.fail(str("invalid JSON: ", right_tokens), file, line); return; }
    var ad: json::Node[>..] = []; var ab: u8[>..] = [];
    var bd: json::Node[>..] = []; var bb: u8[>..] = [];
    let l, le = json::parse(left_tokens, ad, ab); let r, re = json::parse(right_tokens, bd, bb);
    if !l || !r { t.fail(str("invalid JSON: ", le, re), file, line); return; }
    if !gt_same_json(l, r, 0) { t.fail("JSON differs or exceeds depth 256", file, line); }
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
