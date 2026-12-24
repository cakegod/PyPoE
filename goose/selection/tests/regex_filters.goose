import selection from "..";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

struct Example { pattern: const u8[:], subject: const u8[:], expected: i32 }

fn test_start_matching_matches_python_on_common_patterns(t: Test&) {
    // Expected values are from Python 3.15 re.compile(pattern).match(subject).
    let examples = [
        Example { "(?=Any)Any$", "Any", 1 },
        Example { "(?=Any)Any$", "AnyOther", 0 },
        Example { "(?!Any)A.*", "Another", 1 },
        Example { "(?!Any)A.*", "Any", 0 },
        Example { "a|b$", "ax", 1 },
        Example { "a|b$", "bx", 0 },
        Example { "Any$", "Any\n", 1 },
        Example { "^Any$", "xxAny", 0 },
        Example { "Any", "xxAny", 0 },
        Example { "Any", "AnyOther", 1 },
        Example { "(?P<n>A)(?P=n)", "AA", 1 },
        Example { "(?P<n>A)(?P=n)", "AB", 0 },
        Example { "A(?<=A)B", "AB", 1 },
        Example { "A(?<!A)B", "AB", 0 },
        Example { "(?i)any", "ANY", 1 },
        Example { "\\bA", "A", 1 },
        Example { "\\bA", "AB", 1 },
        Example { "\\d+", "١", 1 },
        Example { "a{2,3}", "a", 0 },
        Example { "\\$", "$", 1 },
        Example { "", "", 1 },
    ];
    for example in examples {
        var error: u8[512] = [0; 512];
        let handle = selection::compile(example.pattern, error[..]);
        defer selection::close(handle);
        t.equal(handle != 0, true, example.pattern);
        if handle != 0 {
            t.equal(selection::match_start(handle, example.subject, error[..]), example.expected, example.pattern);
            t.equal(error[0], 0, example.pattern);
        }
    }
}

fn test_regex_compiles_once_and_rejects_invalid_patterns(t: Test&) {
    var error: u8[512] = [0; 512];
    let handle = selection::compile("(?=Any)Any$", error[..]);
    defer selection::close(handle);
    t.equal(handle != 0, true);
    t.equal(selection::match_start(handle, "Any", error[..]), 1);
    t.equal(selection::match_start(handle, "Another", error[..]), 0);
    t.equal(selection::match_start(handle, "Any", error[..]), 1);
    for invalid in ["(", "[", "\\C"] {
        let rejected = selection::compile(invalid, error[..]);
        defer selection::close(rejected);
        t.equal(rejected, 0, invalid);
        t.equal(error[0] != 0, true, invalid);
    }
}

fn test_regex_errors_are_not_silent_nonmatches(t: Test&) {
    var error: u8[512] = [0; 512];
    let handle = selection::compile("(*NO_AUTO_POSSESS)(*NO_START_OPT)(a+)+$", error[..]);
    defer selection::close(handle);
    t.equal(handle != 0, true);
    t.equal(selection::match_start(handle, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa!", error[..]), -1);
    t.equal(error[0] != 0, true);
    let invalid_utf8: u8[1] = [255];
    t.equal(selection::match_start(handle, invalid_utf8[..], error[..]), -1);
    t.equal(error[0] != 0, true);
    let oversized: u8[8193] = [97; 8193];
    t.equal(selection::compile(oversized[..], error[..]), 0);
    t.equal(error[0] != 0, true);
    t.equal(selection::match_start(0, "Any", error[..]), -1);
    t.equal(error[0] != 0, true);
}

fn test_extended_selector_accepts_only_the_lookahead_subset(t: Test&) {
    for supported in ["(?=Any)Any$", "^(?!Other)(?:Any|AnyOther)$", "(?=A.)A.*", "(?=\\$)\\$"] {
        t.truth(selection::supports_lookahead(supported));
        var error: u8[512] = [0; 512];
        let handle = selection::compile(supported, error[..]);
        defer selection::close(handle);
        t.truth(handle != 0);
    }
    for rejected in ["Any$", "(?=A)(*ACCEPT)", "(?=Any)\\K", "(?=Any)\\w+", "(?i)(?=Any)Any", "(?=A)(?<name>A)", "(?=A)(?<=A)", "(?=A)[AB]", "(?=A)A{2}", "(?=é)é", "\\(?=A)"] {
        t.equal(selection::supports_lookahead(rejected), false, rejected);
    }
    // The safe alphabet alone does not establish a syntactically valid pattern.
    t.truth(selection::supports_lookahead("(?=Any"));
    var error: u8[512] = [0; 512];
    let invalid = selection::compile("(?=Any", error[..]);
    defer selection::close(invalid);
    t.equal(invalid, 0);
    t.truth(error[0] != 0);
}
