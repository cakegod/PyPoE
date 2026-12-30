// Independent contract for the checked-in PoE 1 ItemClasses fixture.
import os;
import json;
import std;
import testing;
import process;
import .tables_helpers;

fn itemclasses_export(t: Test&) {
    run_export(t, false);
}

fn itemclasses_compact_export(t: Test&) {
    run_export(t, true);
}

fn table_search(t: Test&) {
    var repo: u8[>..] = [];
    t.check(env("PYPOE_TEST_REPO", repo));
    let exe = str(repo, "/.cache/goose/pypoe");
    let program: const u8[:] = exe[..];
    let _, hits, err = t.command([program, "--offline", "table", "find", "itemclasses.dat", "--game", "1"], ProcessOptions { cwd: repo, limit: 262144 });
    t.equal(hits, "ItemClasses.dat\n");
    t.equal(err, "");
    let _, current, _ = t.command([program, "--offline", "table", "find", "IndexableMonsterMods"], ProcessOptions { cwd: repo, limit: 262144 });
    t.equal(current, "IndexableMonsterMods.dat\n");
    let _, old, old_err = t.command([program, "--offline", "table", "find", "IndexableMonsterMods", "--patch", "0.5.5.10"], ProcessOptions { cwd: repo, limit: 262144 });
    t.equal(old, "");
    t.equal(old_err, "");
    let _, invalid, usage = t.command([program, "--offline", "table", "find", "--game", "1", "--patch", "0.5.5.10"], ProcessOptions { cwd: repo, limit: 262144 }, Exit.Code { 2 });
    t.equal(invalid, "");
    t.check(find(usage, "Table names vary by patch only for PoE 2.") >= 0);
}

fn missing_table_candidates(t: Test&) {
    var repo: u8[>..] = [];
    t.check(env("PYPOE_TEST_REPO", repo));
    let exe = str(repo, "/.cache/goose/pypoe");
    let program: const u8[:] = exe[..];
    let root = t.temp_dir("", Scratch.Fresh);
    let _, out, err = t.command([program, "--offline", "table", "export", "--quiet", "--game", "1", "--data-dir", root, "ItemClasses.dat"], ProcessOptions { cwd: repo }, Exit.Code { 1 });
    t.equal(out, "");
    t.equal(err, str("Error: Table \"ItemClasses.dat\" not found. Looked for: ",
        "Data/ItemClasses.datc64, Data/ItemClasses.dat64, Data/ItemClasses.dat. (root: ", root, ")\n"));
}
