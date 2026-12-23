import std;
import os;
import lint from "./lint";

// os.is_dir follows links. Never recurse through a discovered symlink.
extern "libc.so.6" { fn readlink(path: const u8&, byte: u8&, size: u64) -> i64; }
fn linked(path: u8[:]) -> bool {
    let terminated = str(path, "\0");
    var byte: u8 = 0;
    return readlink(terminated[0], byte, 1) >= 0;
}

import diagnostics;
struct Dir { path: const u8[:], depth: i64 }
fn level_name(level: lint::Level) -> const u8[:] {
    if level == lint::Level.Allow { return "allow"; }
    if level == lint::Level.Warn { return "warn"; }
    return "deny";
}

let usage = "goose-lint [OPTIONS] [FILE|DIR|-]...";

fn report_error(message: u8[:]) {
    write_stderr(str("goose-lint: ", message, "\n"));
    exit(2);
}

fn main() {
    let argv = args();
    var paths:  u8[:][>..]       = [];
    var levels: lint::Level[>..] = [];
    for rule in lint::rules { levels.push(rule.level); }
    var output = "text";
    var flags = true;
    var i = 1;
    while i < argv.len {
        let arg = argv[i];
        i++;
        if !flags || arg == "-" || !starts_with(arg, "-") { paths.push(arg); continue; }
        if arg == "--" { flags = false; continue; }
        if arg == "--list" {
            for rule in lint::rules { print(rule.id, " [", rule.group, ", ", level_name(rule.level), "]: ", rule.message); }
            return;
        }
        if arg == "--help" || arg == "-h" {
            print(usage);
            print("Recursively check .goose files (default: current directory). Use - for stdin.");
            print("    --list              list rules, groups and defaults");
            print("    --explain ID        show rationale and examples");
            print("-A, --allow SELECTOR    silence a rule or group");
            print("-W, --warn SELECTOR     warn on a rule or group");
            print("-D, --deny SELECTOR     fail on a rule or group");
            print("    --deny-warnings     same as -D warnings");
            print("    --format FORMAT     text (default), short or json-lines");
            return;
        }
        let allow = arg == "--allow" || arg == "-A";
        let warn = arg == "--warn" || arg == "-W";
        let deny = arg == "--deny" || arg == "-D" || arg == "--deny-warnings";
        if !allow && !warn && !deny && arg != "--format" && arg != "--explain" { report_error(str("unknown option: ", arg, "\n", usage)); }
        if arg != "--deny-warnings" && i == argv.len { report_error(str(arg, " requires an argument")); }
        let value = if arg == "--deny-warnings" { "warnings" } else { argv[i] };
        if arg != "--deny-warnings" { i++; }
        if arg == "--format" {
            if value != "short" && value != "text" && value != "json-lines" { report_error(str("unknown output format: ", value)); }
            output = value;
            continue;
        }
        if arg == "--explain" {
            for rule in lint::rules {
                if rule.id != value { continue; }
                print(rule.id, " [", rule.group, ", ", level_name(rule.level), "]\n", rule.message, "\n\n", rule.why);
                var facts: u8[>..] = [];
                lint::fact_names(rule.facts, facts);
                print("\nFacts: ", facts);
                print("\nBefore:\n    ", rule.before, "\nInstead:\n    ", rule.after);
                return;
            }
            report_error(str("unknown rule: ", value));
        }
        var matched = value == "warnings";
        for rule, j in lint::rules {
            if value == rule.group || value == rule.id || (value == "all" && rule.level != lint::Level.Allow) || (value == "warnings" && levels[j] == lint::Level.Warn) {
                levels[j] = if allow { lint::Level.Allow } else if warn { lint::Level.Warn } else { lint::Level.Deny };
                matched = true;
            }
        }
        if !matched { report_error(str("unknown rule or group: ", value)); }
    }
    var failed = false;
    fn check(path: u8[:], stdin: bool) {
        var source: u8[>..] = [];
        if stdin { read_stdin(source); }
        else if !file_exists(path) || !read_file(path, source) { report_error(str("cannot read ", path)); }
        var hits: lint::Hit[>..] = [];
        lint::scan(source, hits);
        for hit in hits {
            let level = levels[hit.rule];
            if level == lint::Level.Allow { continue; }
            if level == lint::Level.Deny { failed = true; }
            let diag = lint::make_diagnostic(path, hit, level);
            report(diag, source, output);
        }
    }
    var dirs:  Dir[>..] = [];
    var names: u8[>..]  = [];
    if paths.len == 0 { dirs.push(Dir { ".", 0 }); }
    for path in paths {
        if path == "-" { check("<stdin>", true); }
        else if is_dir(path) { dirs.push(Dir { path, 0 }); }
        else { check(path, false); }
    }
    var next = 0;
    while next < dirs.len {
        let dir = dirs[next];
        next++;
        if dir.depth > 64 { report_error(str("directory nesting too deep: ", dir.path)); }
        var entries: u8[>..] = [];
        if !list_dir(dir.path, entries) { report_error(str("cannot list ", dir.path)); }
        each_split(entries, '\n') { name =>
            if name.len > 0 && name[0] != '.' && name != "build" {
                let child = str(dir.path, "/", name);
                if linked(child) {}
                else if is_dir(child) {
                    let start = names.len;
                    names.append(child);
                    dirs.push(Dir { names[start..], dir.depth + 1 });
                } else if ends_with(name, ".goose") { check(child, false); }
            }
        };
    }
    if failed { exit(1); }
}
