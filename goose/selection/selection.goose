namespace selection;
import std;

extern fn selection_regex_open(source: const u8[:], error: u8[:]) -> u64;
extern fn selection_regex_match(handle: u64, subject: const u8[:], error: u8[:]) -> i32;
extern fn selection_regex_close(handle: u64);

// A compile-once candidate for start-of-string filters. PCRE2 and Python re
// differ outside their common syntax; don't use this as a Python validator.
// For example, \Z, Unicode word/case classes, and accepted escapes differ.
fn compile(source: u8[:], error: u8[:]) -> u64 {
    return selection_regex_open(source, error);
}

// The caller must distinguish an execution error (-1) from no match (0).
// Each handle owns mutable scratch space and is not shared across threads.
fn match_start(handle: u64, subject: u8[:], error: u8[:]) -> i32 {
    return selection_regex_match(handle, subject, error);
}

fn close(handle: u64) { selection_regex_close(handle); }

// Only opt rejected DFA patterns into the compatible lookahead subset. This
// excludes PCRE-only constructs, flags, shorthand classes and Unicode escapes;
// it is intentionally narrower than Python's full grammar. PCRE2 still checks
// grouping, quantifier placement and the rest of the syntax before execution.
fn supports_lookahead(source: u8[:]) -> bool {
    var lookahead = false;
    var i = 0;
    while i < source.len {
        let c = source[i];
        if c < 32 || c >= 127 || contains("[]{}", c) { return false; }
        if c == '\\' {
            i++;
            if i == source.len || !contains("\\.^$*+?()[]{}|", source[i]) { return false; }
        } else if c == '(' && i + 1 < source.len {
            if source[i + 1] == '*' { return false; }
            if source[i + 1] == '?' {
                if i + 2 >= source.len || !contains("=!:", source[i + 2]) { return false; }
                if source[i + 2] != ':' { lookahead = true; }
            }
        }
        i++;
    }
    return lookahead;
}
