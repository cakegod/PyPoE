namespace lint;
import std;

enum Level { Allow, Warn, Deny }
enum Id { CountedLoop, IndexLen, UncheckedCast, UnmetExpectation }

// Facts a rule may request. The shared analysis builds each fact once per
// source file; rules never rescan or reparse a file.
let FACT_COMMENTS = 1;
let FACT_SYNTAX = 2;
let FACT_SCOPES = 4;
let FACT_BINDINGS = 8;
let FACT_LINES = 16;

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
    Rule { Id.UncheckedCast, "unchecked-cast", "restriction", Level.Allow,
        "explicitly unchecked conversion", "verify that losing bits is intentional",
        "as! skips debug range checks. For an integer that must fit, validate the bounds explicitly; as alone does not enforce them in release builds.",
        "let n = 42; let byte = n as! u8; print(byte);", "let n = 42; if n >= 0 && n <= 255 { print(n as u8); }",
        FACT_SYNTAX },
    Rule { Id.UnmetExpectation, "unmet-expectation", "suspicious", Level.Warn,
        "lint expectation was not met", "remove the stale comment or correct the rule ID",
        "A trailing expectation must match one finding on this line. Do not leave an exception after fixing its cause.",
        "print(42); // goose-lint: expect unchecked-cast", "print(42);",
        FACT_COMMENTS | FACT_LINES },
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
}
