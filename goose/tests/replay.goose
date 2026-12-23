// One row per CLI invocation, with deduplicated binary snapshots. No Python
// fixture loader, network, game installation or persistent state is needed.
import std;
import os;
import base64;
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";

fn fixture_integer<T>(t: T&, field: u8[:]) -> i64 {
    let n, ok = parse_int(field);
    if !ok || n < 0 { t.fail(str("invalid fixture index: ", field)); }
    return n;
}

fn expand(data: u8[:], dir: u8[:]) -> u8[>..] {
    var result: u8[>..] = [];
    format_replaced(result, data, "{cwd}", dir);
    return result;
}

fn blob<T>(t: T&, data: u8[:], offsets: i64[:], id: u8[:]) -> const u8[:] {
    let n = fixture_integer(t, id);
    if n + 1 >= offsets.len { t.fail(str("invalid fixture index: ", id)); }
    return data[offsets[n]..offsets[n + 1]];
}

fn dir_entries<T>(t: T&, dir: u8[:]) -> u8[>..] {
    var names: u8[>..] = [];
    if !list_dir(dir, names) { t.fail(str("cannot list directory: ", dir)); }
    return names;
}

fn entry_count(list: u8[:]) -> i64 {
    var count = 0;
    for name in split(list, '\n') { if name.len > 0 { count++; } }
    return count;
}

fn case_label(name: u8[:], index: i64) -> u8[>..] {
    var label: u8[>..] = [];
    format(label, "row", index, "-");
    for c in name {
        if c > 32 && c <= 126 && c != '[' && c != ']' { label.push(c); }
        else { label.push('_'); }
    }
    return label;
}

fn write_tree<T>(t: T&, dir: u8[:], tree: u8[:], data: u8[:], offsets: i64[:]) {
    for entry in split(tree, '\n') {
        let id, path, ok = split_once(entry, '\t');
        if !ok || path.len == 0 || path[0] == '/' || find(path, "..") >= 0 { t.fail(entry); }
        t.truth(ok);
        let target = str(dir, "/", path);
        if id == "-" {
            let made = make_dir(target);
            if !made { t.fail(target); }
            t.truth(made);
        } else {
            let content = expand(blob(t, data, offsets, id), dir);
            t.write_fixture(dir, path, content);
        }
    }
}

fn verify_tree<T>(t: T&, name: u8[:], dir: u8[:], tree: u8[:], data: u8[:], offsets: i64[:]) {
    // Every expected file must exist. Count children of all expected
    // directories too, so unexpected side effects cannot pass unnoticed.
    var remaining = entry_count(dir_entries(t, dir));
    for entry in split(tree, '\n') {
        let id, path, ok = split_once(entry, '\t');
        if !ok || path.len == 0 || path[0] == '/' || find(path, "..") >= 0 { t.fail(entry); }
        t.truth(ok);
        let target = str(dir, "/", path);
        remaining--;
        if id == "-" {
            remaining += entry_count(dir_entries(t, target));
        } else if id == "*" {
            let present = file_exists(target);
            if !present { t.fail(target); }
            t.truth(present);
        } else {
            let expected = expand(blob(t, data, offsets, id), dir);
            t.file_equal(target, expected);
        }
    }
    if remaining != 0 { t.fail(str(name, ": unexpected output files")); }
    t.equal(remaining, 0);
}

fn check_stderr<T>(t: T&, name: u8[:], dir: u8[:], check: u8[:], err: u8[:], data: u8[:], offsets: i64[:]) {
    if check == "!" {
        let diagnostic = err.len > 0;
        if !diagnostic { t.fail(name); }
        t.truth(diagnostic);
    } else if check == "-" {
        return;
    } else if starts_with(check, "+") {
        for fragment in split(check, ';') {
            let part = trim(fragment);
            if part.len == 0 { t.fail(check); }
            else if part[0] == '+' { t.contains(err, part[1..]); }
            else if part[0] == '-' { t.excludes(err, part[1..]); }
            else { t.fail(check); }
        }
    } else {
        let expected = expand(blob(t, data, offsets, check), dir);
        t.bytes_equal(err, expected);
    }
}

fn check_row<T>(t: T&, name: u8[:], fields: const u8[:][:], row_index: i64, data: u8[:], offsets: i64[:], repo: u8[:]) {
    let expected_code = fixture_integer(t, fields[3]);
    let dir = t.sandbox();
    let input_tree = blob(t, data, offsets, fields[1]);
    write_tree(t, dir, input_tree, data, offsets);
    let exe = str(repo, "/.cache/goose/pypoe");
    var argv: (const u8[:])[>..] = [exe[..]];
    let command = expand(fields[6], dir);
    if command.len > 0 {
        for part in split(command, '|') { argv.push(part); }
    }
    let home_path = str(dir, "/home");
    let home = if is_dir(home_path) { home_path[..] } else { dir[..] };
    var home_env = str("HOME=", home);
    var user_env = str("USERPROFILE=", home);
    var data_env = str("APPDATA=", home);
    var environment: (const u8[:])[>..] = ["LANG=C.UTF-8", home_env[..], user_env[..], data_env[..]];
    let out, err = t.expect(argv[..], ProcessOptions { cwd: dir, limit: 262144, environment: environment }, expected_code);
    if starts_with(fields[4], "ids:") {
        var ids: u8[>..] = [];
        for line in split(out, '\n') {
            let key, value, found = split_once(line, '=');
            if found && trim(key) == "|metadata_id" { format(ids, trim(value), "\n"); }
        }
        let expected = expand(blob(t, data, offsets, fields[4][4..]), dir);
        t.bytes_equal(ids, expected);
    } else {
        let expected = expand(blob(t, data, offsets, fields[4]), dir);
        t.bytes_equal(out, expected);
    }
    check_stderr(t, name, dir, fields[5], err, data, offsets);
    let output_tree = blob(t, data, offsets, fields[2]);
    verify_tree(t, name, dir, output_tree, data, offsets);
}

fn test_replay(t: Test&) {
    let lines = split(embed_file("fixtures/replay/files.b64"), '\n');
    var data:    u8[>..]  = [];
    var offsets: i64[>..] = [];
    for line in lines {
        offsets.push(data.len);
        if !base64::decode(data, line) { t.fail("invalid replay data"); }
    }
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.fail("PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    var filter: u8[>..] = [];
    env("PYPOE_REPLAY", filter);
    var parity: u8[>..] = [];
    let rows = if env("PYPOE_PARITY", parity) && parity == "1" { embed_file("fixtures/replay/parity.tsv") } else { embed_file("fixtures/replay/cases.tsv") };
    var seen = 0;
    var index = 0;
    for row in split(rows, '\n') {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        if fields.len != 7 { t.fail(row); }
        let name = fields[0];
        let current = index;
        index++;
        if find(name, filter) < 0 && filter.len > 0 { continue; }
        seen++;
        t.named(case_label(name, current)) {
            t.context("case", name) {
                check_row(t, name, fields[..], current, data[..], offsets[..], repo[..]);
            };
        };
    }
    if seen == 0 { t.fail(str("no replay cases match: ", filter)); }
    t.truth(seen > 0);
}
