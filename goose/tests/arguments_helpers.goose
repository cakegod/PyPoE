import knowledge from "../knowledge";
import profiling from "../profiling";
import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import os;
import dictionary;
import testing;
import process;

// Use the actual parser and stop at its dispatch boundary, including for
// commands that would require a network connection or could write files.
fn check_examples<T>(t: T&) {
    var count = 0;
    var index = 0;
    for line in split(embed_file("fixtures/guide-cases.tsv"), '\n') {
        if line.len == 0 { continue; }
        let label = str("example", index);
        index++;
        t.it(label) {
            let argv = split(line, '\t');
            var visited = false;
            run_cli(argv) { request =>
                if request.program != "pypoe tui" && command_info(request.program).children.len > 0 { t.check(false, line); }
                if request.program == "pypoe wiki publish" || request.publish { t.check(false, line); }
                visited = true;
                false
            };
            if !visited { t.check(false, line); }
            t.check(visited);
            count++;
        };
    }
    if count == 0 { t.check(false, "missing guide examples"); }
    t.check(count > 0);
}

fn check_option<T>(t: T&, route: u8[:], flag: u8[:], options: u8[:], fallback: u8[:]) {
    let rule = command_info(str("pypoe ", route)).option_rule(flag);
    let ok = rule.found && rule.values == options && rule.fallback == fallback;
    if !ok { t.check(false, str(route, " ", flag)); }
    t.check(ok);
}

fn check_catalogue<T>(t: T&) {
    var routes = dictionary<const u8[:], bool> {};
    var index = 0;
    for line in split(embed_file("fixtures/route-cases.tsv"), '\n') {
        if line.len == 0 { continue; }
        let label = str("route", index);
        index++;
        t.it(label) {
            let path, expected, ok = split_once(line, '\t');
            let task = command_info(path);
            let valid = ok && routes.insert(path, true) && starts_with(task.text, str("Usage: ", path));
            if !valid { t.check(false, line); }
            t.check(valid);
            if task.local_options != expected {
                print(task.local_options);
                t.check(false, line);
            }
            t.equal(task.local_options, expected);
        };
    }
    if routes.count != 41 { t.check(false, "public command count"); }
    t.equal(routes.count, 41);
    index = 0;
    for line in split(embed_file("../data/commands.tsv"), '\n') {
        let path, rest, ok = split_once(line, '\t');
        if !starts_with(path, "pypoe") { continue; }
        let label = str("command", index);
        index++;
        t.it(label) {
            let command = command_info(path);
            let mismatch = (command.children.len == 0 || path == "pypoe tui" || path == "pypoe") != routes.contains(path);
            if mismatch { t.check(false, path); }
            t.check(!mismatch);
            let missing_summary = command.children.len == 0 && command.summary.len == 0;
            if missing_summary { t.check(false, path); }
            t.check(!missing_summary);
        };
    }
    check_option(t, "unique export", "--format", "wikitext lua", "wikitext");
    check_option(t, "table export", "--format", "json parquet", "json");
    check_option(t, "gem check", "--format", "summary json", "summary");
    check_option(t, "map export", "--kind", "item series atlas", "item");
    for route in ["build verify", "table find", "tui table"] { check_option(t, route, "--game", "1 2", "2"); }
    for route in ["table export", "tui table"] { check_option(t, route, "--language", "", ""); }
    var choices: u8[>..] = [];
    for i in 50 { if i > 0 { choices.push(' '); } format(choices, i + 1); }
    check_option(t, "wiki publish", "--batch-size", choices, "25");
}

fn check_indexed_selection<T>(t: T&, topic: const u8[:]) {
    let fields = game::layout("Id:ref|string", 8);
    var data: u8[>..] = [];
    binary::write_u32le(data, 2);
    binary::write_i64le(data, 8);
    binary::write_i64le(data, 14);
    data.resize(data.len + 8, 0xbb);
    for id in "AB" { data.push(id); data.resize(data.len + 5, 0); }
    let table = game::open_dat(data, fields, 8);
    var visited = false;
    run_cli(["pypoe", topic, "export", "--id", "B", "--id", "A"]) { r =>
        if r.program != str("pypoe ", topic, " export") || r.ids.len != 2 { t.check(false, topic); }
        let empty: const u8[:][] = [];
        let request = WikiRequest { topic, 1, empty, r.ids, empty, empty, "", false };
        let options = RowOptions {};
        let rows = select_rows(table, request, options, "");
        let ok = rows.len == 2 && rows[0] == 1 && rows[1] == 0;
        if !ok { t.check(false, topic); }
        visited = true;
        false
    };
    if !visited { t.check(false, topic); }
    t.check(visited);
}

fn run_modifier<T>(t: T&, exe: u8[:], client: u8[:], dir: u8[:], extra: const (const u8[:])[:]) -> u8[>..] {
    var argv: (const u8[:])[>..] = [exe[..], "mod", "export", "--offline", "--game", "1", "--data-dir", client[..]];
    argv.append(extra);
    var home = str("HOME=", dir);
    var profile = str("USERPROFILE=", dir);
    var data = str("APPDATA=", dir);
    var environment: (const u8[:])[>..] = ["LANG=C.UTF-8", home[..], profile[..], data[..]];
    let _, out, _ = t.command(argv[..], ProcessOptions { cwd: dir, limit: 262144, environment: environment[..] }, Exit.Code { 0 });
    return out;
}

// Search accepts normalized spellings. Export lookup uses the stricter folded key.
fn check_search<T>(t: T&, choices: Choice[:], count: i64, query: u8[:], expected: const u8[:][:]) {
    t.it(query) {
        let hits = search(choices, count, query);
        t.equal(hits.len, expected.len);
        for hit, i in hits { t.equal(choices[hit.index].name, expected[i]); }
    };
}
