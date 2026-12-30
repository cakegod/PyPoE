import std;
import os;
import testing;
import process;
import client_test from "./client_test";
import .cli_helpers;
fn routes(t: Test&) {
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
        t.check(starts_with(direct, str("Usage: ", path)));
        routes++;
        let usage = split(direct, '\n')[0];
        if path == "pypoe schema generate" && (find(usage, "(--upstream | SOURCE)") < 0 || find(usage, "-o FILE") >= 0) { t.check(false, usage); }
        if path == "pypoe wiki compare" && (find(usage, "--wiki-snapshot FILE") < 0 || find(usage, "--live") < 0) { t.check(false, usage); }
        if path == "pypoe wiki publish" && (find(usage, "APPROVAL") < 0 || find(usage, "--sha256 HASH") < 0) { t.check(false, usage); }
    }
    if routes != 40 { t.check(false, "missing help routes"); }
}
fn invalid_options(t: Test&) {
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
fn rejections(t: Test&) {
    // Stop at the real dispatch boundary, even if a future regression accepts
    // a download, publish or login command that must have been rejected.
    for row in split(embed_file("fixtures/rejections.tsv"), '\n') {
        if row.len == 0 || row[0] == '#' { continue; }
        let hint, words, ok = split_once(row, '\t');
        if !ok { t.check(false, row); }
        let local = starts_with(words, "area|") || starts_with(words, "mastery|") || starts_with(words, "--offline|") || starts_with(words, "unique|") || starts_with(words, "schema|");
        let out, err = capture(t, str(if local { "" } else { "@parse|" }, words), 2);
        if out.len > 0 || err.len == 0 || (hint != "-" && find(err, hint) < 0) { t.check(false, str(row, ": ", err)); }
        if starts_with(hint, "pypoe gem inspect:") && !starts_with(err, str(hint, "\n")) { t.check(false, row); }
    }
    for vector in ["build|download|--latest|--cache-dir", "wiki|compare|--live|--draft", "wiki|compare|--wiki-snapshot", "wiki|audit|--live|--cache-file", "unique|export|Widowhail|--output", "start|--data-dir", "site|export|--live|--output-dir", "wiki|compare|--live|--data-dir", "wiki|compare|--live|--state-dir"] {
        let fields = split(vector, '|');
        for blank in ["", " \t"] {
            let out, err = capture(t, str("@parse|", vector, "|", blank), 2);
            t.equal(out.len, 0); t.check(find(err, fields[fields.len - 1]) >= 0); t.check(find(err, "non-blank") >= 0);
        }
    }
}
