import json;
import std;
import os;
import testing;
import process;
import .validation_helpers;

fn schemas(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    schemas(s);
}
fn options(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    options(s, repo);
}
fn profiles(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    profiles(s);
}
fn persistence(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    persistence(s, repo);
}
fn local_paths(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    local_paths(s, repo);
}
fn uniques(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    uniques(s);
}
fn unique_files(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    unique_files(s);
}
fn protect_files(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    protect_files(s, repo);
}

fn find_and_exact_export(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    s.setup("names.json", snapshot("Bleed I|Bleed II|Bleeding Concoction|Old Mjölner|Mjölner|Ice Nova|Fire Nova|New|Old Name II", "{\"Old Name\":\"New\",\"Old Names\":\"New\"}"));
    let option = str("|--unique-snapshot|", s.folder(), "/names.json");
    let expected = ["Bleed I\nBleeding Concoction\n", "Bleed I\nBleed II\nBleeding Concoction\n", "Mjölner\nOld Mjölner\n", "Ice Nova\n", "New\nOld Name II\n"];
    for query, i in ["BleedI", "bleed-i", "  MJOLNER ", "nova ice", "old name"] {
        let out, err = s.run(str("unique|find|", query, option));
        t.equal(out, expected[i], query);
    }
    for query in ["BleedI", "Mjolner"] {
        s.failure(str("unique|export|", query, option), 1, "No matching export");
    }
}

fn passive_selection(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    s.failure("passive|export", 2, "Give a name");
    s.failure("passive|export|--id|x|--rows|0|1", 2, "not allowed");
    s.failure("passive|export|--alternate|--rows|2|2", 2, "START < STOP");
    s.failure("passive|export|--filter-id|x|--all", 2, "remove --all");
    s.failure("passive|export|--id|x|--game|1", 1, "PoE 2");
}
