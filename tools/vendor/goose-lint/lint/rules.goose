namespace lint;
import std;

enum Level { Allow, Warn, Deny }
enum Id { CountedLoop, IndexLen, NegativeIndex, ReversedSlice, NegativeSlice, UncheckedCast, SelfAssignment, UnmetExpectation, PushLoopAppend }

// Facts a rule may request. The shared analysis builds each fact once per
// source file; rules never rescan or reparse a file.
let FACT_COMMENTS = 1;
let FACT_SYNTAX = 2;
let FACT_SCOPES = 4;
let FACT_BINDINGS = 8;
let FACT_LINES = 16;
let FACT_TYPES = 32;

struct Rule {
    code:    Id,
    id:      const u8[:], group: const u8[:], level: Level,
    message: const u8[:], help: const u8[:],
    why:     const u8[:], before: const u8[:], after: const u8[:],
    facts:   i64,
}
let rules = [
    Rule { Id.CountedLoop, "counted-loop", "style", Level.Warn,
        "zero-based range used as a count", "use the length directly as the loop bound",
        "Goose defines `for i in n` as `for i in 0..n`. Both evaluate the bound once. This is a readability suggestion, not a speed claim.",
        "let items = [1, 2]; for i in 0..items.len { print(i); }", "let items = [1, 2]; for i in items.len { print(i); }",
        FACT_SYNTAX },
    Rule { Id.IndexLen, "index-len", "correctness", Level.Deny,
        "array indexed one past the end", "check for an empty array before reading its last element",
        "The length is an exclusive bound, not a valid element index. To add an element to a growable array, use push instead.",
        "let xs = [1, 2]; print(xs[xs.len]);", "let xs = [1, 2]; if xs.len > 0 { print(xs[xs.len - 1]); }",
        FACT_SYNTAX | FACT_SCOPES | FACT_BINDINGS },
    Rule { Id.NegativeIndex, "negative-index", "correctness", Level.Deny,
        "negative constant index is always out of bounds", "use a non-negative index and check the array length",
        "Goose checks every array and slice index against 0 <= index < length in every build. A literal negative index cannot satisfy the lower bound, so evaluating it always aborts.",
        "let xs = [1, 2, 3]; print(xs[-1]);", "let xs = [1, 2, 3]; print(xs[xs.len - 1]);",
        FACT_SYNTAX },
    Rule { Id.ReversedSlice, "reversed-slice", "correctness", Level.Deny,
        "slice start is after its end", "swap the bounds or make the start no greater than the end",
        "A Goose slice check requires 0 <= start <= end <= length in every build. Two integer literals with start > end can never satisfy that check, so evaluating this slice always aborts.",
        "let xs = [1, 2, 3]; print(xs[3..1]);", "let xs = [1, 2, 3]; print(xs[1..3]);",
        FACT_SYNTAX },
    Rule { Id.NegativeSlice, "negative-slice", "correctness", Level.Deny,
        "negative constant slice bound is always out of bounds", "use a non-negative bound, or ^k to count from the end",
        "A Goose slice check requires 0 <= start <= end <= length in every build. A negative literal start cannot satisfy 0 <= start, and a negative literal end cannot satisfy 0 <= start <= end, so evaluating this slice always aborts. The ^k form counts from the end safely.",
        "let xs = [1, 2, 3]; print(xs[..-1]);", "let xs = [1, 2, 3]; print(xs[..^1]);",
        FACT_SYNTAX },
    Rule { Id.UncheckedCast, "unchecked-cast", "restriction", Level.Allow,
        "explicitly unchecked conversion", "verify that losing bits is intentional",
        "as! skips debug range checks. For an integer that must fit, validate the bounds explicitly; as alone does not enforce them in release builds.",
        "let n = 42; let byte = n as! u8; print(byte);", "let n = 42; if n >= 0 && n <= 255 { print(n as u8); }",
        FACT_SYNTAX },
    Rule { Id.SelfAssignment, "self-assignment", "suspicious", Level.Warn,
        "self-assignment has no effect", "remove the assignment or assign a different value",
        "Both sides resolve to the same plain local binding. A plain name has no index, field or call that could run code; the store writes the value already at that location back to it, so the statement has no effect.",
        "{ var x = 1; x = x; print(x); }", "{ var x = 1; print(x); }",
        FACT_SYNTAX | FACT_SCOPES | FACT_BINDINGS },
    Rule { Id.UnmetExpectation, "unmet-expectation", "suspicious", Level.Warn,
        "lint expectation was not met", "remove the stale comment or correct the rule ID",
        "A trailing expectation must match one finding on this line. Do not leave an exception after fixing its cause.",
        "print(42); // goose-lint: expect unchecked-cast", "print(42);",
        FACT_COMMENTS | FACT_LINES },
    Rule { Id.PushLoopAppend, "push-loop-append", "style", Level.Warn,
        "push loop can be append", "replace the loop with out.append(xs)",
        "Fires only when the shared fact layer proves all preconditions: the body is one unused out.push(x); x is a plain loop variable of for x in xs with no other binder or control escape; out and xs are provably non-aliasing; destination and source element types are exactly equal and fixed-size; neither element holds linear or self-relative values; out is writable; and out is a grow-only or grow-shrink array, where append has the same guaranteed success as push. Limited arrays are excluded because a capacity failure aborts at a different source line. Unknown, cross-file, call-result, generic or untyped facts stay silent.",
        "{ var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); } print(out); }", "{ var out: i64[>..] = []; let xs = [1, 2]; out.append(xs); print(out); }",
        FACT_TYPES | FACT_SYNTAX | FACT_SCOPES | FACT_BINDINGS },
];
struct Hit { rule: i64, line: i64, column: i64, offset: i64, width: i64 }

fn rule_index(code: Id) -> i64 {
    for r, i in rules { if r.code == code { return i; } }
    return -1;
}
fn fact_names(facts: i64, out: u8[>..]&) {
    if (facts & FACT_COMMENTS) != 0 { out.append("comments"); }
    if (facts & FACT_SYNTAX) != 0 { if out.len > 0 { out.append(", "); } out.append("syntax"); }
    if (facts & FACT_SCOPES) != 0 { if out.len > 0 { out.append(", "); } out.append("scopes"); }
    if (facts & FACT_BINDINGS) != 0 { if out.len > 0 { out.append(", "); } out.append("bindings"); }
    if (facts & FACT_LINES) != 0 { if out.len > 0 { out.append(", "); } out.append("lines"); }
    if (facts & FACT_TYPES) != 0 { if out.len > 0 { out.append(", "); } out.append("types"); }
}
