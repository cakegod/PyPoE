import std;
import os;

// Goose v2026.6 has no subprocess API. The test runner executes these argv
// vectors without shell evaluation and records both streams and the exit code.
fn main() {
    let argv = args();
    let emit = argv.len == 1;
    var index = 0;
    fn invoke(command: u8[:], code: i64, out: u8[>..]&, err: u8[>..]&) {
        if emit { print(command); return; }
        let base = str(argv[1], "/", index);
        var status: u8[>..] = [];
        if !read_file(str(base, ".status"), status) || !read_file(str(base, ".out"), out) || !read_file(str(base, ".err"), err) { abort(command); }
        if status != str(code) { abort(str(command, ": expected ", code, ", got ", status, ": ", err)); }
        index++;
    }
    fn reject(command: u8[:], hint: u8[:], secret: bool = false) {
        var out: u8[>..] = [];
        var err: u8[>..] = [];
        invoke(command, 2, out, err);
        if !emit && (out.len != 0 || err.len == 0 || find(err, hint) < 0 || (secret && find(err, "private") >= 0)) { abort(command); }
    }
    for action in ["verify", "download"] { reject(str("@parse|build|", action, "|--table| "), "--table"); }
    var routes = 0;
    for row in split(embed_file("fixtures/route-cases.tsv"), '\n') {
        let path, flags, ok = split_once(row, '\t');
        if !ok || path == "pypoe" { continue; }
        var route: u8[>..] = [];
        for word in words(path[6..]) {
            if route.len > 0 { route.push('|'); }
            route.append(word);
        }
        var direct: u8[>..] = [];
        var flag:   u8[>..] = [];
        var err:    u8[>..] = [];
        invoke(str("help|", route), 0, direct, err);
        invoke(str(route, "|--help"), 0, flag, err);
        routes++;
        if emit { continue; }
        if direct != flag || !starts_with(direct, str("Usage: ", path)) || err.len > 0 { abort(path); }
        let usage = split(direct, '\n')[0];
        if path == "pypoe schema generate" && (find(usage, "(--upstream | SOURCE)") < 0 || find(usage, "-o FILE") >= 0) { abort(usage); }
        if path == "pypoe wiki compare" && (find(usage, "--wiki-snapshot FILE") < 0 || find(usage, "--live") < 0) { abort(usage); }
        if path == "pypoe wiki publish" && (find(usage, "APPROVAL") < 0 || find(usage, "--sha256 HASH") < 0) { abort(usage); }
    }
    if routes != 40 { abort("missing help routes"); }
    for extra in ["edits.json", "--publish", "--"] { reject(str("help|wiki|publish|", extra), "pypoe wiki publish --help"); }
    for prefix in ["", "--debug|", "--config|my.conf|unique|", "unique|--quiet|", "unique|export|Widowhail|", "config|get|", "help|", "help|unique|", "help|unique|export|"] {
        for suffix in ["--wiki-password|private", "--wiki-password=private"] { reject(str(prefix, suffix), "--wiki-password", true); }
    }
    for prefix in ["", "gem|", "help|gem|", "module|export|"] {
        for suffix in ["-w|private", "-wprivate", "-w=private"] { reject(str(prefix, suffix), "-w", true); }
    }
    for prefix in ["", "unique|", "unique|export|Widowhail|"] {
        for suffix in ["-qw|private", "-qwprivate", "-qw=private"] { reject(str(prefix, suffix), "-w", true); }
    }
    reject("--confing|file|config", "--config");
    reject("gem|inspect", "pypoe gem inspect \"Ice Nova\"");
    reject("item|export|--filter-name|[", "invalid regular expression");
    reject("item|export|--filter-id|", "give a pattern");
    reject("wiki|publish", "pypoe wiki publish --help");
    reject("gem|export|Ice Nova|--text|ice.wiki|-o|package", "--text");
    for route in ["advanced", "data", "poe2wiki", "dat", "fetch", "export", "gem-review", "settings", "setup", "update"] { reject(str(route, "|--help"), "invalid choice"); }
    for flag in ["--wiki", "--wiki-password", "--wiki-purge-cache", "--publish"] { reject(str("ascendancy|export|Deadeye|", flag), str("unrecognized arguments: ", flag)); }
    // Stop at the real dispatch boundary, even if a future regression accepts
    // a download, publish or login command that must have been rejected.
    for row in split(embed_file("fixtures/rejections.tsv"), '\n') {
        if row.len == 0 || row[0] == '#' { continue; }
        let hint, words, ok = split_once(row, '\t');
        if !ok { abort(row); }
        var out: u8[>..] = [];
        var err: u8[>..] = [];
        let local = starts_with(words, "area|") || starts_with(words, "mastery|") || starts_with(words, "--offline|") || starts_with(words, "unique|") || starts_with(words, "schema|");
        invoke(str(if local { "" } else { "@parse|" }, words), 2, out, err);
        if emit { continue; }
        if out.len > 0 || err.len == 0 || (hint != "-" && find(err, hint) < 0) { abort(str(row, ": ", err)); }
        if starts_with(hint, "pypoe gem inspect:") && !starts_with(err, str(hint, "\n")) { abort(row); }
    }
    for vector in ["build|download|--latest|--cache-dir", "wiki|compare|--live|--draft", "wiki|compare|--wiki-snapshot", "wiki|audit|--live|--cache-file", "unique|export|Widowhail|--output", "start|--data-dir", "site|export|--live|--output-dir", "wiki|compare|--live|--data-dir", "wiki|compare|--live|--state-dir"] {
        let fields = split(vector, '|');
        for blank in ["", " \t"] {
            var out: u8[>..] = [];
            var err: u8[>..] = [];
            invoke(str("@parse|", vector, "|", blank), 2, out, err);
            if !emit && (out.len != 0 || find(err, fields[fields.len - 1]) < 0 || find(err, "non-blank") < 0) { abort(vector); }
        }
    }
}
