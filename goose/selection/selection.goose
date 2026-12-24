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
