// Independent contract for the checked-in PoE 1 ItemClasses fixture.
import os;
import json;
import std;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";

fn integer<T>(t: T&, node: json::Node?, expected: i64) {
    let value, ok = json::as_i64(node);
    if !ok || value != expected { t.fail(str("expected integer ", expected)); }
    t.equal(value, expected);
}

fn label<T>(t: T&, node: json::Node?, expected: u8[:]) {
    let value, ok = json::as_string(node);
    if !ok || value != expected { t.fail(str("expected string ", expected)); }
    t.equal(value, expected);
}

fn array<T>(t: T&, node: json::Node?, expected: i64) {
    guard node else { t.fail("missing array"); return; }
    match node.val {
        Arr a => { t.equal(a.count, expected); },
        _ => { t.fail("expected array"); },
    }
}

fn check_export<T>(t: T&, text: u8[:], compact: bool) {
    let line_break = ends_with(text, "\n") && ((find(text, "\n") == text.len - 1) == compact);
    if !line_break { t.fail("incorrect JSON line breaks"); }
    t.truth(line_break);
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    guard root else { t.fail(err); return; }
    array(t, root, 1);
    let table = root.first;
    label(t, json::member(table, "filename"), "ItemClasses.dat");
    integer(t, json::member(table, "record_length"), 153);
    let header = json::member(table, "header");
    let id = json::member(header, "Id");
    label(t, json::member(id, "type"), "ref|string");
    integer(t, json::member(id, "rowid"), 0);
    let rows = json::member(table, "data");
    guard rows else { t.fail("missing rows"); return; }
    array(t, rows, 105);
    var i = 0;
    json::each(rows) { row =>
        if i == 0 {
            label(t, json::member(row, "Id"), "LifeFlask");
            label(t, json::member(row, "Name"), "Life Flasks");
            array(t, json::member(row, "IdentifyAchievements"), 0);
            let missing = json::member(row, "PickedUpQuest");
            guard missing else { t.fail("omitted nullable column"); return; }
            match missing.val { Null => {}, _ => { t.fail("expected JSON null"); } }
            let flag, ok = json::as_bool(json::member(row, "CanBeCorrupted"));
            if !ok || !flag { t.fail("expected true boolean"); }
            t.truth(ok && flag);
        }
        if i == 25 {
            let ids = json::member(row, "IdentifyAchievements");
            guard ids else { t.fail("missing list"); return; }
            array(t, ids, 1);
            integer(t, ids.first, 9539);
        }
        if i == 104 {
            label(t, json::member(row, "Id"), "VisualBowArrow");
            label(t, json::member(row, "Name"), "");
        }
        i++;
    };
}

fn run_export<T>(t: T&, compact: bool) {
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.fail("PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    let exe = str(repo, "/.cache/goose/pypoe");
    let data_dir = str(repo, "/tests/fixtures/minimal_data");
    var argv: (const u8[:])[>..] = [];
    argv.push(exe[..]);
    argv.append(["--offline", "table", "export", "--quiet", "--game", "1", "--data-dir"]);
    argv.push(data_dir[..]);
    argv.append(["ItemClasses", "--objects", "--record-length"]);
    if compact { argv.push("--compact"); }
    let out, _ = t.expect(argv[..], ProcessOptions { cwd: repo, limit: 262144 });
    check_export(t, out, compact);
}

fn test_itemclasses_export(t: Test&) {
    run_export(t, false);
}

fn test_itemclasses_compact_export(t: Test&) {
    run_export(t, true);
}

fn test_table_search(t: Test&) {
    var repo: u8[>..] = [];
    t.truth(env("PYPOE_TEST_REPO", repo));
    let exe = str(repo, "/.cache/goose/pypoe");
    let program: const u8[:] = exe[..];
    let hits, err = t.expect([program, "--offline", "table", "find", "itemclasses.dat", "--game", "1"], ProcessOptions { cwd: repo, limit: 262144 });
    t.equal(hits, "ItemClasses.dat\n");
    t.equal(err, "");
    let current, _ = t.expect([program, "--offline", "table", "find", "IndexableMonsterMods"], ProcessOptions { cwd: repo, limit: 262144 });
    t.equal(current, "IndexableMonsterMods.dat\n");
    let old, old_err = t.expect([program, "--offline", "table", "find", "IndexableMonsterMods", "--patch", "0.5.5.10"], ProcessOptions { cwd: repo, limit: 262144 });
    t.equal(old, "");
    t.equal(old_err, "");
    let invalid, usage = t.expect([program, "--offline", "table", "find", "--game", "1", "--patch", "0.5.5.10"], ProcessOptions { cwd: repo, limit: 262144 }, 2);
    t.equal(invalid, "");
    t.contains(usage, "Table names vary by patch only for PoE 2.");
}

fn test_missing_table_candidates(t: Test&) {
    var repo: u8[>..] = [];
    t.truth(env("PYPOE_TEST_REPO", repo));
    let exe = str(repo, "/.cache/goose/pypoe");
    let program: const u8[:] = exe[..];
    let root = t.sandbox();
    let out, err = t.expect([program, "--offline", "table", "export", "--quiet", "--game", "1", "--data-dir", root, "ItemClasses.dat"], ProcessOptions { cwd: repo }, 1);
    t.equal(out, "");
    t.equal(err, str("Error: Table \"ItemClasses.dat\" not found. Looked for: ",
        "Data/ItemClasses.datc64, Data/ItemClasses.dat64, Data/ItemClasses.dat. (root: ", root, ")\n"));
}
