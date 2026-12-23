import std;
import dictionary;
import os;
import json;

extern fn gt_fixture(root: const u8[:], relative: const u8[:], data: const u8[:]) -> i32;
extern fn gt_same_file(left: const u8[:], right: const u8[:]) -> i32;

enum RowId { Named { id: u8[], label: u8[] }, Number { value: i64 } }
enum Outcome { Pass, Skip { message: u8[] }, Fail { message: u8[] }, Pending { message: u8[] } }
struct Row { id: RowId.., outcome: Outcome.., ns: i64 = 0 }
struct RetryCase { seed: i64, index: i64 }
root struct Test {
    binary_paths:        u8[>..]                       = [],
    label_counts:        dictionary<const u8[:], i64>  = dictionary<const u8[:], i64> {},
    reserved_labels:     u8[>..]                       = [],
    retries:             dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    retry_rows:          bool                          = false,
    prior:               RetryCase[>..]                = [],
    verified:            RetryCase[>..]                = [],
    timed:               bool                          = false,
    in_generated:        bool                          = false,
    case_start:          i64                           = 0,
    row_done:            bool                          = false,
    callbacks:           i64                           = 0,
    incomplete:          bool                          = false,
    retry:               const u8[:]                   = "",
    row_filter:          const u8[:]                   = "",
    fail_fast:           bool                          = false,
    strict:              bool                          = false,
    seen:                i64                           = 0,
    failed:              bool                          = false,
    pending_outcome:     bool                          = false,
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
    current_label:       u8[>..]  = [],
    current_start:       i64      = 0,
    approvals:           u8[>..]  = [],
    rows:                Row[>..] = [],
}
fn execute<Body>(t: Test&, finalize: bool = true) -> u8[>..] {
    Body();
    if !finalize { return []; }
    if t.callbacks > 0 || t.iteration >= 0 {
        t.incomplete = true;
        if t.iteration >= 0 {
            if t.checks > 0 { t.checks--; }
            if t.current_label.len > 0 {
                return str("incomplete callback: bare return escaped row '", t.current_label, "'; use t.row_return() or t.skip()");
            }
            return str("incomplete case ", t.iteration, ": bare return escaped callback; use t.row_return() or t.skip()");
        }
        return "incomplete callback: bare return escaped callback; use t.row_return() or t.skip()";
    }
    if t.iteration < 0 && t.selected < 0 && t.row_filter.len == 0 && t.retry.len == 0 && !t.failed && !t.pending_outcome {
        if t.expected_cases >= 0 && t.checks != t.expected_cases { return str("expected ", t.expected_cases, " cases, got ", t.checks); }
        if t.expected_assertions >= 0 && t.assertions != t.expected_assertions { return str("expected ", t.expected_assertions, " assertions, got ", t.assertions); }
    }
    if t.iteration < 0 && (t.selected >= 0 || t.row_filter.len > 0 || t.retry.len > 0) && t.checks == 0 && t.verified.len == 0 { return str("no matching case"); }
    return [];
}
fn show<T>(value: T) -> u8[>..] { return str(value); }
fn show(value: u8[:]) -> u8[>..] {
    let limit = 160;
    var out: u8[>..] = [];
    let hex = "0123456789abcdef";
    var i = 0;
    while i < value.len && out.len + 4 < limit {
        let c = value[i];
        if c == '\n' { out.append("\\n"); }
        else if c == '\t' { out.append("\\t"); }
        else if c < 32 || c == 127 { out.append("\\x"); out.push(hex[c >> 4]); out.push(hex[c & 15]); }
        else { out.push(c); }
        i++;
    }
    if i < value.len { format(out, "... (", value.len, " bytes total)"); }
    return out;
}
fn note(reason: u8[:]) -> u8[>..] {
    if reason.len == 0 { return []; }
    return str(" [", reason, "]");
}
// Never guess a helper path from a basename, or read an arbitrary caller path.
fn failure_source(file: u8[:], line: i64) -> u8[>..] {
    var path: u8[>..] = [];
    if line < 1 || !env("GOOSE_TEST_SOURCE_FILE", path) || !(path == file || ends_with(path, str("/", file))) { return []; }
    var source: u8[>..] = [];
    if !read_file(path, source) { return []; }
    var index = 1;
    for row in split(source, '\n') {
        if line == index {
            let text = trim(row);
            if text.len > 0 && text.len <= 240 { return str("\n    ", text); }
            break;
        }
        index++;
    }
    return [];
}
fn fail_raw(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    let current = t.current_label[t.current_start..];
    if t.iteration >= 0 {
        var prefix: u8[>..] = [];
        format(prefix, file, ":", line, ": --seed ", t.seed, " --case ", t.iteration, ": ");
        if current.len > 0 { format(prefix, "row '", current, "': "); }
        return str(prefix, reason, failure_source(file, line)) from execute;
    }
    if current.len > 0 {
        return str(file, ":", line, ": failure in row '", current, "': ", reason, failure_source(file, line)) from execute;
    }
    return str(file, ":", line, ": failure: ", reason, failure_source(file, line)) from execute;
}
// Explicit failure is one assertion. Framework assertions use fail_raw after
// incrementing the counter once, so a failed assertion is still counted once.
fn fail(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    fail_raw(t, reason, file, line);
}
fn gt_apply_policy(t: Test&, message: u8[>..]&) {
    if !t.strict { return; }
    if t.skipped { message.append(" (unexpected skip)"); t.skipped = false; }
    if t.pending_outcome { message.append(" (unexpected pending)"); t.pending_outcome = false; }
}
fn skip(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    if reason.len == 0 { t.fail_raw("missing skip reason", file, line); }
    t.skipped = true;
    return str(reason) from execute;
}
fn record(t: Test&) { t.assertions++; }
// Context values are formatted only on failure, not on the hot path.
fn context<Body>(t, key: u8[:], value) {
    t.callbacks++;
    let reason = execute(t, false) { Body(); };
    t.callbacks--;
    if t.row_done { return "" from execute; }
    if reason.len > 0 { return str(reason, "\n", key, " = ", value) from execute; }
}
// Approved early exit from a row callback. A bare `return` still fails.
fn done_row(t) {
    if t.iteration < 0 || t.in_generated { t.fail_raw("done_row requires a named or numeric row"); }
    t.row_done = true;
    return "" from execute;
}
fn row_return(t) { t.done_row(); }
fn pending(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    if reason.len == 0 { t.fail_raw("missing pending reason", file, line); }
    t.pending_outcome = true;
    return str(reason) from execute;
}
fn xfail<Body>(t, reason: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    if reason.len == 0 { return str(file, ":", line, ": failure: missing pending reason") from execute; }
    t.callbacks++;
    let message = execute(t, false) { Body(); };
    t.callbacks--;
    if t.row_done { return "" from execute; }
    if t.pending_outcome {
        t.pending_outcome = false;
        return str("pending: ", reason, " (", message, ")") from execute;
    }
    if message.len == 0 {
        return str(file, ":", line, ": failure: unexpected pass (XPASS): ", reason) from execute;
    }
    t.pending_outcome = true;
    return str("pending: ", reason, " (", message, ")") from execute;
}
fn expect_assertions(t, n: i64) {
    if n < 0 || t.expected_assertions >= 0 || t.iteration >= 0 { t.fail_raw("invalid assertion expectation"); }
    t.expected_assertions = n;
}
fn expect_cases(t, n: i64) {
    if n < 0 || t.expected_cases >= 0 || t.iteration >= 0 { t.fail_raw("invalid case expectation"); }
    t.expected_cases = n;
}
fn equal(t, actual, expected, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if actual != expected { fail_raw(t, str("expected ", show(expected), ", got ", show(actual), note(reason)), file, line); }
}
fn equal(t, actual, expected, file: u8[:], line: i64) { t.equal(actual, expected, "", file, line); }
fn not_equal(t, actual, expected, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if actual == expected { fail_raw(t, str("unexpected equality: both are ", show(actual), note(reason)), file, line); }
}
fn not_equal(t, actual, expected, file: u8[:], line: i64) { t.not_equal(actual, expected, "", file, line); }
fn truth(t, ok: bool, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !ok { fail_raw(t, str("expected true, got false", note(reason)), file, line); }
}
fn truth(t, ok: bool, file: u8[:], line: i64) { t.truth(ok, "", file, line); }
fn contains(t, text: u8[:], part: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if find(text, part) < 0 { fail_raw(t, str("expected to contain ", show(part), " in ", show(text), note(reason)), file, line); }
}
fn contains(t, text: u8[:], part: u8[:], file: u8[:], line: i64) { t.contains(text, part, "", file, line); }
fn excludes(t, text: u8[:], part: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if find(text, part) >= 0 { fail_raw(t, str("expected not to contain ", show(part), " in ", show(text), note(reason)), file, line); }
}
fn excludes(t, text: u8[:], part: u8[:], file: u8[:], line: i64) { t.excludes(text, part, "", file, line); }
fn empty(t, value, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if value.len != 0 { fail_raw(t, str("expected empty value, got ", show(value), note(reason)), file, line); }
}
fn empty(t, value, file: u8[:], line: i64) { t.empty(value, "", file, line); }
fn nonempty(t, value, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if value.len == 0 { fail_raw(t, str("expected nonempty value", note(reason)), file, line); }
}
fn nonempty(t, value, file: u8[:], line: i64) { t.nonempty(value, "", file, line); }
fn starts_with(t, value: u8[:], part: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !starts_with(value, part) { fail_raw(t, str("expected prefix ", show(part), ", got ", show(value), note(reason)), file, line); }
}
fn starts_with(t, value: u8[:], part: u8[:], file: u8[:], line: i64) { t.starts_with(value, part, "", file, line); }
fn ends_with(t, value: u8[:], part: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !ends_with(value, part) { fail_raw(t, str("expected suffix ", show(part), ", got ", show(value), note(reason)), file, line); }
}
fn ends_with(t, value: u8[:], part: u8[:], file: u8[:], line: i64) { t.ends_with(value, part, "", file, line); }
fn approx(t, actual: f64, expected: f64, tolerance: f64, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !(tolerance >= 0.0 && tolerance <= 1.7976931348623157e308 && abs(actual - expected) <= tolerance) {
        fail_raw(t, str("expected ", expected, " +/- ", tolerance, ", got ", actual, note(reason)), file, line);
    }
}
fn approx(t, actual: f64, expected: f64, tolerance: f64, file: u8[:], line: i64) { t.approx(actual, expected, tolerance, "", file, line); }
fn exists(t, path: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !file_exists(path) && !is_dir(path) { fail_raw(t, str("expected path to exist: ", path, note(reason)), file, line); }
}
fn exists(t, path: u8[:], file: u8[:], line: i64) { t.exists(path, "", file, line); }
fn absent(t, path: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if file_exists(path) || is_dir(path) { fail_raw(t, str("expected path to be absent: ", path, note(reason)), file, line); }
}
fn absent(t, path: u8[:], file: u8[:], line: i64) { t.absent(path, "", file, line); }
fn snapshot(t, actual: u8[:], path: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    var expected: u8[>..] = [];
    var approve:  u8[>..] = [];
    let approving = env("GOOSE_TEST_APPROVE", approve) && approve == "1";
    if !read_file(path, expected) {
        if approving && write_file_atomic(path, actual) {
            t.approvals.append(path); t.approvals.push('\n');
            print("SNAPSHOT CREATED ", path, " (", actual.len, " bytes)");
            return;
        }
        fail_raw(t, str("cannot read snapshot: ", path, " (expected file; actual ", actual.len, " bytes ", show(actual), ")", note(reason)), file, line);
        return;
    }
    if actual == expected { return; }
    var i = 0;
    while i < actual.len && i < expected.len && actual[i] == expected[i] { i++; }
    let difference = str(path, ": first difference at byte ", i, " (expected ", expected.len, " bytes, got ", actual.len, ")\nexpected:", hex_window(expected, i), "\nactual:  ", hex_window(actual, i), note(reason));
    if approving && write_file_atomic(path, actual) {
        t.approvals.append(path); t.approvals.push('\n');
        print("SNAPSHOT UPDATED ", difference);
        return;
    }
    fail_raw(t, difference, file, line);
}
fn snapshot(t, actual: u8[:], path: u8[:], file: u8[:], line: i64) { t.snapshot(actual, path, "", file, line); }
fn hex_window(bytes: u8[:], offset: i64) -> u8[>..] {
    let digits = "0123456789abcdef";
    var result: u8[>..] = [];
    for c in bytes[offset..min(bytes.len, offset + 12)] { result.push(' '); result.push(digits[c >> 4]); result.push(digits[c & 15]); }
    if result.len == 0 { result.append(" EOF"); }
    return result;
}
fn compare_bytes(t, actual: u8[:], expected: u8[:], path: u8[:], file: u8[:], line: i64, reason: u8[:] = "") {
    if actual == expected { return; }
    var i = 0;
    while i < actual.len && i < expected.len && actual[i] == expected[i] { i++; }
    fail_raw(t, str(path, ": first difference at byte ", i, " (expected ", expected.len, " bytes, got ", actual.len, ")\nexpected:", hex_window(expected, i), "\nactual:  ", hex_window(actual, i), note(reason)), file, line);
}
fn file_equal(t, path: u8[:], expected: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    var actual: u8[>..] = [];
    if !read_file(path, actual) { fail_raw(t, str("cannot read file: ", path, note(reason)), file, line); return; }
    compare_bytes(t, actual, expected, path, file, line, reason);
}
fn file_equal(t, path: u8[:], expected: u8[:], file: u8[:], line: i64) { t.file_equal(path, expected, "", file, line); }
fn unchanged(t, path: u8[:], expected: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    t.file_equal(path, expected, reason, file, line);
}
fn unchanged(t, path: u8[:], expected: u8[:], file: u8[:], line: i64) { t.file_equal(path, expected, "", file, line); }
fn bytes_equal(t, actual: u8[:], expected: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t); compare_bytes(t, actual, expected, "bytes", file, line, reason); }
fn bytes_equal(t, actual: u8[:], expected: u8[:], file: u8[:], line: i64) { t.bytes_equal(actual, expected, "", file, line); }

// Typed collection, order and range assertions. Failures identify the item or
// position that differed instead of only printing a boolean.
fn contains_item(t, items, item, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    for value in items { if value == item { return; } }
    fail_raw(t, str("expected collection to contain ", show(item), ", got ", show(items), note(reason)), file, line);
}
fn contains_item(t, items, item, file: u8[:], line: i64) { t.contains_item(items, item, "", file, line); }
fn excludes_item(t, items, item, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    for value in items { if value == item { fail_raw(t, str("expected collection not to contain ", show(item), " in ", show(items), note(reason)), file, line); return; } }
}
fn excludes_item(t, items, item, file: u8[:], line: i64) { t.excludes_item(items, item, "", file, line); }
fn same_items(t, actual, expected, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if actual.len != expected.len { fail_raw(t, str("expected ", expected.len, " items, got ", actual.len, ": expected ", show(expected), ", got ", show(actual), note(reason)), file, line); return; }
    var i = 0;
    while i < actual.len && actual[i] == expected[i] { i++; }
    if i < actual.len { fail_raw(t, str("item ", i, " differs: expected ", show(expected[i]), ", got ", show(actual[i]), note(reason)), file, line); }
}
fn same_items(t, actual, expected, file: u8[:], line: i64) { t.same_items(actual, expected, "", file, line); }
fn same_set(t, actual, expected, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    for value in actual {
        var found = false;
        for wanted in expected { if value == wanted { found = true; break; } }
        if !found { fail_raw(t, str("unexpected item ", show(value), " in ", show(actual), "; expected ", show(expected), note(reason)), file, line); return; }
    }
    for value in expected {
        var found = false;
        for wanted in actual { if value == wanted { found = true; break; } }
        if !found { fail_raw(t, str("missing item ", show(value), " in ", show(actual), note(reason)), file, line); return; }
    }
}
fn same_set(t, actual, expected, file: u8[:], line: i64) { t.same_set(actual, expected, "", file, line); }
fn less(t, actual, bound, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !(actual < bound) { fail_raw(t, str("expected ", show(actual), " < ", show(bound), note(reason)), file, line); }
}
fn less(t, actual, bound, file: u8[:], line: i64) { t.less(actual, bound, "", file, line); }
fn greater(t, actual, bound, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !(actual > bound) { fail_raw(t, str("expected ", show(actual), " > ", show(bound), note(reason)), file, line); }
}
fn greater(t, actual, bound, file: u8[:], line: i64) { t.greater(actual, bound, "", file, line); }
fn in_range(t, value, low, high, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    if !(value >= low && value <= high) { fail_raw(t, str("expected ", show(value), " in range [", show(low), ", ", show(high), "]", note(reason)), file, line); }
}
fn in_range(t, value, low, high, file: u8[:], line: i64) { t.in_range(value, low, high, "", file, line); }
fn same_file(t, left: u8[:], right: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) { record(t);
    let result = gt_same_file(str(left, "\0"), str(right, "\0"));
    if result < 0 { fail_raw(t, str("cannot stat file identity: ", left, " and ", right, note(reason)), file, line); }
    else if result != 0 { fail_raw(t, str("expected same file: ", left, " and ", right, " have different device/inode", note(reason)), file, line); }
}
fn same_file(t, left: u8[:], right: u8[:], file: u8[:], line: i64) { t.same_file(left, right, "", file, line); }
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
fn json_equal(t, actual: u8[:], expected: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    let left_ok, left_tokens = tokenize_json(actual);
    if !left_ok { fail_raw(t, str("invalid JSON in actual: ", left_tokens, note(reason)), file, line); return; }
    let right_ok, right_tokens = tokenize_json(expected);
    if !right_ok { fail_raw(t, str("invalid JSON in expected: ", right_tokens, note(reason)), file, line); return; }
    var ad: json::Node[>..] = []; var ab: u8[>..] = [];
    var bd: json::Node[>..] = []; var bb: u8[>..] = [];
    let l, le = json::parse(left_tokens, ad, ab); let r, re = json::parse(right_tokens, bd, bb);
    if !l || !r { fail_raw(t, str("invalid JSON: ", le, re, note(reason)), file, line); return; }
    if !gt_same_json(l, r, 0) { fail_raw(t, str("JSON differs or exceeds depth 256\nexpected: ", show(expected), "\nactual:   ", show(actual), note(reason)), file, line); }
}
fn json_equal(t, actual: u8[:], expected: u8[:], file: u8[:], line: i64) { t.json_equal(actual, expected, "", file, line); }

// Fixtures and scratch directories live in testing, so pure format suites do
// not need the process module. temp_dir() is per test; sandbox() is fresh.
fn temp_dir(t) -> u8[>..] {
    var root: u8[>..] = [];
    if !env("GOOSE_TEST_TMP", root) || root.len == 0 { t.fail_raw("missing scratch directory: GOOSE_TEST_TMP is not set"); }
    let name = str(root, "/case-", t.id);
    if !make_dir(name) { t.fail_raw(str("cannot create test directory: ", name)); }
    return name;
}
fn sandbox(t) -> u8[>..] {
    let path = str(t.temp_dir(), "/", t.sandbox_id);
    t.sandbox_id++;
    if is_dir(path) || !make_dir(path) { t.fail_raw(str("cannot create fresh sandbox: ", path)); }
    return path;
}
fn check_fixture_path(t, relative: u8[:], label: u8[:]) {
    if find(relative, "\0") >= 0 { t.fail_raw("NUL in fixture path"); }
    for component in split(relative, '/') {
        if component.len == 0 || component == "." || component == ".." { t.fail_raw(str("expected a relative fixture path: ", relative, " (", label, ")")); }
    }
}
fn write_fixture(t, root: u8[:], relative: u8[:], data: u8[:]) {
    t.check_fixture_path(relative, "write_fixture");
    if find(root, "\0") >= 0 || gt_fixture(str(root, "\0"), str(relative, "\0"), data) != 0 { t.fail_raw(str("cannot write fixture: ", relative)); }
}
fn fixture(t, relative: u8[:], data: u8[:]) -> u8[>..] {
    return t.fixture(t.temp_dir(), relative, data);
}
fn temp_dir(t, relative: u8[:]) -> u8[>..] {
    return t.make_fixture_dir(t.temp_dir(), relative);
}
fn binary(t, name: u8[:]) -> const u8[:] {
    var path: u8[>..] = [];
    if !env(str("GOOSE_TEST_BINARY_", name), path) || !file_exists(path) { t.fail_raw(str("missing binary: ", name)); }
    let start = t.binary_paths.len;
    t.binary_paths.append(path);
    return t.binary_paths[start..];
}
fn fixture(t, root: u8[:], relative: u8[:], data: u8[:]) -> u8[>..] {
    t.write_fixture(root, relative, data); return str(root, "/", relative);
}
fn make_fixture_dir(t, root: u8[:], relative: u8[:]) -> u8[>..] {
    t.check_fixture_path(relative, "make_fixture_dir");
    var current = str(root);
    for component in split(relative, '/') {
        let next = str(current, "/", component);
        current = copy(next);
        if !make_dir(current[..]) { t.fail_raw(str("cannot create fixture directory: ", current)); }
    }
    return current;
}
fn repo_root(t) -> u8[>..] {
    var root: u8[>..] = [];
    if env("GOOSE_TEST_REPO", root) && root.len > 0 { return root; }
    if env("PWD", root) && root.len > 0 { return root; }
    t.fail_raw("cannot determine repository root: GOOSE_TEST_REPO and PWD are unset");
    return str(".");
}
fn suite_root(t) -> u8[>..] {
    var root: u8[>..] = [];
    if env("GOOSE_TEST_SOURCE_DIR", root) && root.len > 0 { return root; }
    return t.repo_root();
}
fn fixture_path(t, relative: u8[:]) -> u8[>..] {
    if starts_with(relative, "/") { return str(relative); }
    if find(relative, "\0") >= 0 { t.fail_raw("NUL in fixture path"); }
    var base: u8[>..] = [];
    if env("GOOSE_TEST_FIXTURES", base) && base.len > 0 { return str(base, "/", relative); }
    return str(t.suite_root(), "/", relative);
}
fn repo_path(t, relative: u8[:]) -> u8[>..] {
    if starts_with(relative, "/") { return str(relative); }
    return str(t.repo_root(), "/", relative);
}
fn read_fixture(t, relative: u8[:]) -> u8[>..] {
    let path = t.fixture_path(relative);
    var data: u8[>..] = [];
    if !read_file(path, data) { t.fail_raw(str("cannot read fixture: ", relative, " (", path, ")")); }
    return data;
}
// Runtime fixture read resolved from the suite directory. Goose's compile-time
// embed_file() intrinsic always resolves relative to the source file that names
// it, so a cross-module helper cannot redirect that intrinsic; use this helper
// for suite-relative shared data that does not need compile-time embedding.
fn embed_fixture(t, relative: u8[:]) -> u8[>..] { return t.read_fixture(relative); }
fn copy_fixture(t, source: u8[:], root: u8[:], relative: u8[:]) -> u8[>..] {
    let path = if starts_with(source, "/") { str(source) } else { t.fixture_path(source) };
    var data: u8[>..] = [];
    if !read_file(path, data) { t.fail_raw(str("cannot read source fixture: ", source, " (", path, ")")); }
    t.write_fixture(root, relative, data);
    return str(root, "/", relative);
}
fn entries(t, path: u8[:]) -> u8[>..] {
    var names: u8[>..] = [];
    if !list_dir(path, names) { t.fail_raw(str("cannot list directory: ", path)); }
    return names;
}
fn entry_names(t, path: u8[:]) -> u8[>..] {
    // Flat copy with NUL separators (Goose arrays cannot hold growable slices).
    let raw = t.entries(path);
    var names: u8[>..] = [];
    for part in split(raw, if find(raw, "\0") >= 0 { '\0' } else { '\n' }) {
        if part.len == 0 { continue; }
        if names.len > 0 { names.push(0); }
        names.append(part);
    }
    return names;
}
fn expect_entries(t, path: u8[:], expected: const (const u8[:])[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    let packed = t.entry_names(path);
    var count = 0;
    for name in split(packed, 0) { if name.len > 0 { count++; } }
    if count != expected.len {
        fail_raw(t, str("expected ", expected.len, " entries in ", path, ", got ", count, ": ", show(packed), note(reason)), file, line);
        return;
    }
    for wanted in expected {
        var found = false;
        for name in split(packed, 0) { if name.len > 0 && name == wanted { found = true; break; } }
        if !found { fail_raw(t, str("missing entry ", show(wanted), " in ", path, "; got ", show(packed), note(reason)), file, line); return; }
    }
    for name in split(packed, 0) {
        if name.len == 0 { continue; }
        var found = false;
        for wanted in expected { if name == wanted { found = true; break; } }
        if !found { fail_raw(t, str("unexpected entry ", show(name), " in ", path, "; expected ", show(expected), note(reason)), file, line); return; }
    }
}
fn expect_entries(t, path: u8[:], expected: const (const u8[:])[:], file: u8[:], line: i64) { t.expect_entries(path, expected, "", file, line); }

// Environment gates for opt-in project modes. env_required returns the value or
// skips with a reason naming the missing variable; env_lines parses a
// newline-separated list into a flat NUL-separated list (split(result, 0)).
fn env_required(t, name: u8[:], hint: u8[:]) -> u8[>..] {
    var value: u8[>..] = [];
    if !env(name, value) || value.len == 0 {
        t.skip(str(hint, ": set ", name));
    }
    return value;
}
fn env_lines(t, name: u8[:], hint: u8[:]) -> u8[>..] {
    let raw = t.env_required(name, hint);
    var out: u8[>..] = [];
    for line in split(raw, '\n') {
        if line.len == 0 { continue; }
        if out.len > 0 { out.push(0); }
        out.append(line);
    }
    if out.len == 0 { t.skip(str(hint, ": ", name, " contains no paths")); }
    return out;
}

// Suite arguments after the runner's `--` separator. The runner exports only
// the count of trailing arguments (GOOSE_TEST_SUITE_ARGC), so raw_args never
// depends on the runner's fixed argument layout.
fn raw_args(t) -> u8[:][>..] {
    let all = args();
    var raw_count: u8[>..] = [];
    if !env("GOOSE_TEST_SUITE_ARGC", raw_count) {
        t.fail("GOOSE_TEST_SUITE_ARGC is not set; run suite arguments through goose-test");
        return [];
    }
    let count, ok = parse_int(raw_count);
    if !ok || count < 0 || count > all.len {
        t.fail(str("invalid GOOSE_TEST_SUITE_ARGC: ", show(raw_count)));
        return [];
    }
    var out: u8[:][>..] = [];
    for i in all.len - count..all.len { out.push(all[i]); }
    return out;
}
fn first_raw_arg(t) -> const u8[:] {
    let values = t.raw_args();
    if values.len == 0 { return ""; }
    return values[0];
}

fn encode_label(label: u8[:]) -> u8[>..] {
    let hex = "0123456789ABCDEF";
    var out: u8[>..] = [];
    for c in label {
        if (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.' || c == ',' {
            out.push(c);
        } else {
            out.push('%'); out.push(hex[c >> 4]); out.push(hex[c & 15]);
        }
    }
    return out;
}
fn row_id(row: Row&) -> u8[>..] {
    match row.id {
        Named named => { return str(named.id); },
        Number number => { return str(number.value); },
    }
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
fn row_pending(row: Row&) -> bool {
    match row.outcome { Pending => { return true; }, _ => { return false; }, }
}
fn row_message(row: Row&) -> const u8[:] {
    match row.outcome {
        Skip &skipped => { return skipped.message; },
        Fail &failed => { return failed.message; },
        Pending &pending => { return pending.message; },
        _ => { return ""; },
    }
}
fn generated_label(seed: i64, index: i64) -> u8[>..] { return str("seed=", seed, ",case=", index); }
fn require_iteration_assertion(t: Test&, before: i64) {
    if t.strict && before == t.assertions { return "no assertions" from execute; }
}
// Encoded labels never contain literal @ or #. Reserve decimal IDs for cases
// and keep only unsuffixed bases in the index, including on filtered runs.
fn unique_label(t, label: u8[:], explicit: bool = false) -> u8[>..] {
    if label.len == 0 { fail_raw(t, "invalid case label: empty id"); }
    var numeric = true;
    for c in label { if c < '0' || c > '9' { numeric = false; break; } }
    var base = if numeric { str("@", label) } else { encode_label(label) };
    let count = t.label_counts.get(base[..]);
    if count {
        if explicit { fail_raw(t, str("duplicate case id: ", label)); }
        count++;
        format(base, "#", count);
    } else {
        let start = t.reserved_labels.len;
        t.reserved_labels.append(base);
        t.label_counts.insert(t.reserved_labels[start..], 1);
    }
    return base;
}
fn run_row<Body>(t, id: u8[:], label: u8[:], number: i64, numeric: bool) {
    if t.iteration >= 0 { t.fail("nested case ranges are ambiguous"); }
    let i = t.seen; t.seen++;
    var allowed = t.selected < 0 || t.selected == i;
    if allowed && t.row_filter.len > 0 {
        let filter = t.row_filter;
        if filter[0] == '=' { allowed = if numeric { filter[1..] == str(number) } else { filter[1..] == label }; }
        else if numeric { allowed = filter == str(number); }
        else { allowed = filter == id || (find(filter, " ") >= 0 && filter == label); }
    }
    if !allowed || (t.failed && t.fail_fast) { return; }
    if t.retry_rows {
        let retry_label: u8[>..] = if numeric { str(number) } else { str(id) };
        if !t.retries.contains(retry_label) { return; }
    }
    t.iteration = i; t.checks++;
    t.current_start = t.current_label.len;
    if numeric { format(t.current_label, number); } else { t.current_label.append(label); }
    let before = t.assertions;
    let start = if t.timed { clock_ns() } else { 0 };
    t.callbacks++;
    var message = execute(t, false) { Body(); };
    t.callbacks--;
    t.row_done = false;
    gt_apply_policy(t, message);
    if t.strict && message.len == 0 && before == t.assertions { message = str("no assertions"); }
    let ns = if t.timed { clock_ns() - start } else { 0 };
    if numeric {
        if t.pending_outcome { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Pending { message: copy(message) }, ns: ns }); }
        else if t.skipped { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Skip { message: copy(message) }, ns: ns }); }
        else if message.len > 0 { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Fail { message: copy(message) }, ns: ns }); }
        else { t.rows.push(Row { id: RowId.Number { value: number }, outcome: Outcome.Pass, ns: ns }); }
    } else {
        let row_id_value = id;
        let row_display = if label.len > 0 { label } else { row_id_value };
        if t.pending_outcome {
            t.rows.push(Row { id: RowId.Named { id: str(row_id_value), label: str(row_display) }, outcome: Outcome.Pending { message: copy(message) }, ns: ns });
        } else if t.skipped {
            t.rows.push(Row { id: RowId.Named { id: str(row_id_value), label: str(row_display) }, outcome: Outcome.Skip { message: copy(message) }, ns: ns });
        } else if message.len > 0 {
            t.rows.push(Row { id: RowId.Named { id: str(row_id_value), label: str(row_display) }, outcome: Outcome.Fail { message: copy(message) }, ns: ns });
        } else {
            t.rows.push(Row { id: RowId.Named { id: str(row_id_value), label: str(row_display) }, outcome: Outcome.Pass, ns: ns });
        }
    }
    if message.len > 0 && !t.skipped && !t.pending_outcome { t.failed = true; }
    t.skipped = false; t.pending_outcome = false; t.iteration = -1; t.current_start = t.current_label.len;
}
fn named<Body>(t, label: u8[:]) {
    let id = t.unique_label(label);
    t.run_row(id, label, -1, false) { Body(); };
}
fn named_id<Body>(t, id: u8[:], label: u8[:]) {
    let value = t.unique_label(id, true);
    t.run_row(value, label, -1, false) { Body(); };
}
fn each<Body>(t, values) {
    if values.len == 0 { t.fail("empty parameter table"); }
    for value in values {
        t.run_row("", "", t.seen, true) { Body(value); };
        if t.fail_fast && t.failed { break; }
    }
}
fn cases<Body>(t, n: i64) {
    if n <= 0 { t.fail("empty parameter range"); }
    for offset in n {
        let i = t.seen;
        t.run_row("", "", i, true) { Body(offset); };
        if t.fail_fast && t.failed { break; }
    }
}
fn cases_prefixed<Body>(t, prefix: u8[:], n: i64) {
    if n <= 0 { t.fail("empty parameter range"); }
    for offset in n {
        let label = str(prefix, offset);
        let id = t.unique_label(label);
        t.run_row(id, label, -1, false) { Body(offset); };
        if t.fail_fast && t.failed { break; }
    }
}
fn each_case<Body>(t, items) { t.cases(items.len) { i => Body(items[i]); }; }
fn each_case_named<Body>(t, prefix: u8[:], items) { t.cases_prefixed(prefix, items.len) { i => Body(items[i]); }; }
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
fn property_rng(seed: i64, index: i64) -> rng {
    return rng { s: ((seed as u64) * 11400714819323198485) ^ (index as u64) ^ (0x1e3779b97f4a7c15) };
}
fn property<Body>(t, n: i64) {
    t.generated(n) { i =>
        var r = rng { s: ((t.seed as u64) * 11400714819323198485) ^ (i as u64) ^ 0x1e3779b97f4a7c15 };
        Body(r);
    };
}
// A deterministic two-variable property. Failures report both values via
// context and retain the seed/case label for --failed replay.
fn property_pair<Body>(t, n: i64, a_low: i64, a_high: i64, b_low: i64, b_high: i64, file: u8[:] = src_file(), line: i64 = src_line()) {
    if a_low > a_high || b_low > b_high { t.fail_raw("expected valid property ranges", file, line); }
    t.generated(n) { i =>
        let r = property_rng(t.seed, i);
        let a = a_low + (rand_u64(r) % ((a_high - a_low + 1) as u64)) as i64;
        let b = b_low + (rand_u64(r) % ((b_high - b_low + 1) as u64)) as i64;
        t.context("a", a) { t.context("b", b) { Body(a, b); }; };
    };
}
// Deterministic structured byte-string generator for parser/format tests.
// Alphabet bytes are chosen uniformly; length is in 0..max_len.
fn property_bytes<Body>(t, n: i64, alphabet: u8[:], max_len: i64) {
    if alphabet.len == 0 { t.fail_raw("expected nonempty alphabet"); }
    if max_len < 0 { t.fail_raw("expected nonnegative max length"); }
    t.property(n) { r =>
        let length = (rand_u64(r) % ((max_len + 1) as u64)) as i64;
        var out: u8[>..] = [];
        for i in length {
            out.push(alphabet[(rand_u64(r) % (alphabet.len as u64)) as i64]);
        }
        Body(out);
    };
}
// Custom shrinker: Shrink(value) returns (next candidate, keep going), and the
// trailing Accept predicate returns true when the property holds. The chain is
// followed within budget, accepting only failing candidates, then reports the
// seed, original input and final shrunk value.
fn check_shrink<Value, Shrink, Accept>(t, input: Value, budget: i64 = 256, file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if budget < 0 { fail_raw(t, "invalid shrink budget", file, line); }
    if Accept(input) { return; }
    var best = input;
    var current = input;
    var remaining = budget;
    while remaining > 0 {
        let candidate, more = Shrink(current);
        if !more { break; }
        current = candidate;
        remaining--;
        if !Accept(candidate) { best = candidate; }
    }
    fail_raw(t, str("--seed ", t.seed, ": counterexample ", show(input), ", shrunk to ", show(best)), file, line);
}
// For monotone predicates, find the smallest nonnegative failing value.
fn integer_property<Accept>(t, n: i64, upper: i64, file: u8[:] = src_file(), line: i64 = src_line()) {
    if upper <= 0 { t.fail_raw("expected positive upper bound", file, line); }
    t.property(n) { r =>
        let value = (rand_u64(r) % (upper as u64)) as i64;
        record(t);
        if !Accept(value) {
            var lo = 0; var hi = value;
            while lo < hi {
                let mid = lo + (hi - lo) / 2;
                if Accept(mid) { lo = mid + 1; } else { hi = mid; }
            }
            fail_raw(t, str("counterexample ", value, ", shrunk to ", lo), file, line);
        }
    };
}
fn boundary_ints(low: i64, high: i64) -> i64[>..] {
    if low > high { return []; }
    var out:        i64[>..] = [];
    var candidates: i64[6]   = [low, low + 1, -1, 0, 1, high];
    for value in candidates {
        if value < low || value > high { continue; }
        var seen = false;
        for previous in out { if previous == value { seen = true; break; } }
        if !seen { out.push(value); }
    }
    if high > low {
        let near = high - 1;
        if near >= low {
            var seen = false;
            for previous in out { if previous == near { seen = true; break; } }
            if !seen { out.push(near); }
        }
    }
    sort(out);
    return out;
}
fn check_int_boundaries<Accept>(t, low: i64, high: i64, file: u8[:] = src_file(), line: i64 = src_line()) {
    let values = boundary_ints(low, high);
    t.each_case(values) { value =>
        record(t);
        if !Accept(value) { fail_raw(t, str("boundary counterexample ", value), file, line); }
    };
}
// Arbitrary (not only monotone) integer property with deterministic shrinking
// toward the low bound and seed/case replay. Failures report the minimal local
// counterexample found by deleting half the distance to low at each step.
fn check_int_range<Accept>(t, n: i64, low: i64, high: i64, budget: i64 = 4096, file: u8[:] = src_file(), line: i64 = src_line()) {
    if low > high { t.fail_raw("expected low <= high", file, line); }
    if n <= 0 { t.fail("empty parameter range"); }
    if budget < 0 { t.fail_raw("invalid shrink budget", file, line); }
    t.generated(n) { i =>
        let r = property_rng(t.seed, i);
        let value = low + (rand_u64(r) % ((high - low + 1) as u64)) as i64;
        record(t);
        if !Accept(value) {
            var best = value;
            var changed = true;
            if value - low <= budget {
                // Exhaustive scan inside the budget guarantees the smallest
                // failing value in [low, value], including non-monotone predicates.
                for candidate in low..value + 1 {
                    if !Accept(candidate) { best = candidate; break; }
                }
                changed = false;
            }
            while changed {
                changed = false;
                if best != low && !Accept(low) { best = low; changed = true; continue; }
                if best > low {
                    var delta = (best - low) / 2;
                    if delta < 1 { delta = 1; }
                    let candidate = best - delta;
                    if !Accept(candidate) { best = candidate; changed = true; }
                }
            }
            fail_raw(t, str("counterexample ", value, ", shrunk to ", best, " (range ", low, "..", high, ")"), file, line);
        }
    };
}
// Deterministic multi-variable integer shrinker. Small domains are scanned
// exhaustively for the lexicographically smallest failing (a, b); larger
// domains shrink each coordinate toward its low bound and keep failures only.
fn check_int_pair<Accept>(t, n: i64, a_low: i64, a_high: i64, b_low: i64, b_high: i64, budget: i64 = 4096, file: u8[:] = src_file(), line: i64 = src_line()) {
    if a_low > a_high || b_low > b_high { t.fail_raw("expected valid property ranges", file, line); }
    if n <= 0 { t.fail("empty parameter range"); }
    if budget < 0 { t.fail_raw("invalid shrink budget", file, line); }
    t.generated(n) { i =>
        let r = property_rng(t.seed, i);
        let a = a_low + (rand_u64(r) % ((a_high - a_low + 1) as u64)) as i64;
        let b = b_low + (rand_u64(r) % ((b_high - b_low + 1) as u64)) as i64;
        record(t);
        if !Accept(a, b) {
            var best_a = a; var best_b = b;
            let a_span = a_high - a_low;
            let b_span = b_high - b_low;
            if a_span <= budget && b_span <= budget && a_span + 1 <= budget / (b_span + 1) {
                var found = false;
                for candidate_a in a_low..a_high + 1 {
                    if found { break; }
                    for candidate_b in b_low..b_high + 1 {
                        if !Accept(candidate_a, candidate_b) {
                            best_a = candidate_a; best_b = candidate_b; found = true; break;
                        }
                    }
                }
            } else {
                var changed = true;
                while changed {
                    changed = false;
                    if best_a != a_low && !Accept(a_low, best_b) { best_a = a_low; changed = true; continue; }
                    if best_a > a_low {
                        var delta = (best_a - a_low) / 2;
                        if delta < 1 { delta = 1; }
                        let candidate = best_a - delta;
                        if !Accept(candidate, best_b) { best_a = candidate; changed = true; continue; }
                    }
                    if best_b != b_low && !Accept(best_a, b_low) { best_b = b_low; changed = true; continue; }
                    if best_b > b_low {
                        var delta = (best_b - b_low) / 2;
                        if delta < 1 { delta = 1; }
                        let candidate = best_b - delta;
                        if !Accept(best_a, candidate) { best_b = candidate; changed = true; }
                    }
                }
            }
            fail_raw(t, str("counterexample (", a, ", ", b, "), shrunk to (", best_a, ", ", best_b, ")"), file, line);
        }
    };
}
// Delete chunks, then individual bytes. The budget bounds expensive predicates.
// This also works for non-monotone predicates. Never report a passing candidate.
// check_bytes and check_string share this deletion shrinker.
fn check_string<Accept>(t, input: u8[:], budget: i64 = 256, file: u8[:] = src_file(), line: i64 = src_line()) {
    t.check_bytes(input, budget, file, line) { candidate => Accept(candidate) };
}
fn check_bytes<Accept>(t, input: u8[:], budget: i64 = 256, file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if budget < 0 { fail_raw(t, "invalid shrink budget", file, line); }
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
    fail_raw(t, str("--seed ", t.seed, ": counterexample ", input.len, " bytes, shrunk to ", best.len, " bytes: ", show(best[..])), file, line);
}
fn is_false(t, actual: bool, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if actual { fail_raw(t, str("expected false, got true", note(reason)), file, line); }
}
fn is_some<T>(t, value: T?, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if !value { fail_raw(t, str("expected present reference", note(reason)), file, line); }
}
fn is_none<T>(t, value: T?, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if value { fail_raw(t, str("expected absent reference", note(reason)), file, line); }
}
fn require_some<T>(t, value: T?, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) -> T& {
    record(t);
    if value { return value; }
    fail_raw(t, str("expected present reference", note(reason)), file, line);
    abort("unreachable");
}
fn file_exists(t, path: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if !file_exists(path) { fail_raw(t, str("expected file: ", path, note(reason)), file, line); }
}
fn dir_exists(t, path: u8[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if !is_dir(path) { fail_raw(t, str("expected directory: ", path, note(reason)), file, line); }
}
fn sorted(t, items, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    for value, i in items {
        if i > 0 && value < items[i - 1] { fail_raw(t, str("out of order at index ", i, note(reason)), file, line); }
    }
}
fn unique(t, items, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    for value, i in items {
        for j in i {
            if items[j] == value { fail_raw(t, str("duplicate at indices ", j, " and ", i, ": ", value, note(reason)), file, line); }
        }
    }
}
fn same_multiset(t, actual, expected, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    record(t);
    if actual.len != expected.len { fail_raw(t, str("expected length ", expected.len, ", got ", actual.len, note(reason)), file, line); }
    var used: bool[>..] = [];
    used.resize(actual.len, false);
    for value, i in expected {
        var matched = false;
        for item, j in actual {
            if !used[j] && item == value { used[j] = true; matched = true; break; }
        }
        if !matched { fail_raw(t, str("missing occurrence at expected index ", i, ": ", value, note(reason)), file, line); }
    }
}
