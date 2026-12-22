import std;
import os;
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";

fn capture(t, command: u8[:], code: i64) -> u8[>..], u8[>..] {
    var root: u8[>..] = [];
    t.truth(env("PYPOE_TEST_ROOT", root));
    let tmp = t.temp_dir();
    let parse = starts_with(command, "@parse|");
    let exe = str(root, if parse { "/.cache/goose/arguments" } else { "/.cache/goose/pypoe" });
    var argv: (const u8[:])[>..] = [];
    argv.push(exe[..]);
    if parse { argv.push("--parse-only"); }
    for part in split(if parse { command[7..] } else { command }, '|') { argv.push(part); }
    let home = str("HOME=", tmp); let profile = str("USERPROFILE=", tmp); let data = str("APPDATA=", tmp);
    let status, out, err = t.command(argv, "", tmp, 10000, 65536, ["LANG=C.UTF-8", home[..], profile[..], data[..]]);
    if status != code { t.fail(str(command, ": expected ", code, ", got ", status, ": ", err)); }
    return out, err;
}
fn reject(t, command: u8[:], hint: u8[:], secret: bool = false) {
    let out, err = capture(t, command, 2);
    t.equal(out.len, 0); t.contains(err, hint);
    if secret { t.excludes(err, "private"); }
}
fn test_routes(t: Test&) {
    var routes = 0;
    for row in split(embed_file("fixtures/route-cases.tsv"), '\n') {
        let path, flags, ok = split_once(row, '\t');
        if !ok || path == "pypoe" { continue; }
        var route: u8[>..] = [];
        for word in words(path[6..]) {
            if route.len > 0 { route.push('|'); }
            route.append(word);
        }
        let direct, err = capture(t, str("help|", route), 0);
        let flag, flag_err = capture(t, str(route, "|--help"), 0);
        t.equal(err.len, 0); t.equal(flag_err.len, 0); t.equal(direct, flag);
        t.truth(starts_with(direct, str("Usage: ", path)));
        routes++;
        let usage = split(direct, '\n')[0];
        if path == "pypoe schema generate" && (find(usage, "(--upstream | SOURCE)") < 0 || find(usage, "-o FILE") >= 0) { t.fail(usage); }
        if path == "pypoe wiki compare" && (find(usage, "--wiki-snapshot FILE") < 0 || find(usage, "--live") < 0) { t.fail(usage); }
        if path == "pypoe wiki publish" && (find(usage, "APPROVAL") < 0 || find(usage, "--sha256 HASH") < 0) { t.fail(usage); }
    }
    if routes != 40 { t.fail("missing help routes"); }
}
fn test_invalid_options(t: Test&) {
    for action in ["verify", "download"] { reject(t, str("@parse|build|", action, "|--table| "), "--table"); }
    for extra in ["edits.json", "--publish", "--"] { reject(t, str("help|wiki|publish|", extra), "pypoe wiki publish --help"); }
    for prefix in ["", "--debug|", "--config|my.conf|unique|", "unique|--quiet|", "unique|export|Widowhail|", "config|get|", "help|", "help|unique|", "help|unique|export|"] {
        for suffix in ["--wiki-password|private", "--wiki-password=private"] { reject(t, str(prefix, suffix), "--wiki-password", true); }
    }
    for prefix in ["", "gem|", "help|gem|", "module|export|"] {
        for suffix in ["-w|private", "-wprivate", "-w=private"] { reject(t, str(prefix, suffix), "-w", true); }
    }
    for prefix in ["", "unique|", "unique|export|Widowhail|"] {
        for suffix in ["-qw|private", "-qwprivate", "-qw=private"] { reject(t, str(prefix, suffix), "-w", true); }
    }
    reject(t, "--confing|file|config", "--config");
    reject(t, "gem|inspect", "pypoe gem inspect \"Ice Nova\"");
    reject(t, "item|export|--filter-name|[", "invalid regular expression");
    reject(t, "item|export|--filter-id|", "give a pattern");
    reject(t, "wiki|publish", "pypoe wiki publish --help");
    reject(t, "gem|export|Ice Nova|--text|ice.wiki|-o|package", "--text");
    for route in ["advanced", "data", "poe2wiki", "dat", "fetch", "export", "gem-review", "settings", "setup", "update"] { reject(t, str(route, "|--help"), "invalid choice"); }
    for flag in ["--wiki", "--wiki-password", "--wiki-purge-cache", "--publish"] { reject(t, str("ascendancy|export|Deadeye|", flag), str("unrecognized arguments: ", flag)); }
}
fn test_rejections(t: Test&) {
    // Stop at the real dispatch boundary, even if a future regression accepts
    // a download, publish or login command that must have been rejected.
    for row in split(embed_file("fixtures/rejections.tsv"), '\n') {
        if row.len == 0 || row[0] == '#' { continue; }
        let hint, words, ok = split_once(row, '\t');
        if !ok { t.fail(row); }
        let local = starts_with(words, "area|") || starts_with(words, "mastery|") || starts_with(words, "--offline|") || starts_with(words, "unique|") || starts_with(words, "schema|");
        let out, err = capture(t, str(if local { "" } else { "@parse|" }, words), 2);
        if out.len > 0 || err.len == 0 || (hint != "-" && find(err, hint) < 0) { t.fail(str(row, ": ", err)); }
        if starts_with(hint, "pypoe gem inspect:") && !starts_with(err, str(hint, "\n")) { t.fail(row); }
    }
    for vector in ["build|download|--latest|--cache-dir", "wiki|compare|--live|--draft", "wiki|compare|--wiki-snapshot", "wiki|audit|--live|--cache-file", "unique|export|Widowhail|--output", "start|--data-dir", "site|export|--live|--output-dir", "wiki|compare|--live|--data-dir", "wiki|compare|--live|--state-dir"] {
        let fields = split(vector, '|');
        for blank in ["", " \t"] {
            let out, err = capture(t, str("@parse|", vector, "|", blank), 2);
            t.equal(out.len, 0); t.contains(err, fields[fields.len - 1]); t.contains(err, "non-blank");
        }
    }
}
