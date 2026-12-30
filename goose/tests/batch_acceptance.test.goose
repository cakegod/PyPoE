import std;
import os;
import json;
import process;
import testing;
import client_test from "./client_test";

// The public CLI is the boundary: the tests do not inject mock builders or
// assume how a failed native projector was isolated.
fn refuses_to_change_an_existing_output(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh);
    t.fixture("client/Data/Balance/ignored", "", Scratch.At { dir });
    t.fixture("drafts/editor.wiki", "editor-owned\n", Scratch.At { dir });
    let _, err = capture_at(t, dir, "--offline|batch|export|--game|2|--data-dir|client|--output-dir|drafts", 1);
    t.check(find(err, "empty") >= 0);
    t.file_bytes_equal(str(dir, "/drafts/editor.wiki"), "editor-owned\n");
    t.check(!file_exists(str(dir, "/drafts/report.json")) && !is_dir(str(dir, "/drafts/report.json")));
    t.check(!file_exists(str(dir, "/drafts/pages.stream")) && !is_dir(str(dir, "/drafts/pages.stream")));
    t.check(!file_exists(str(dir, "/drafts/pages.jsonl")) && !is_dir(str(dir, "/drafts/pages.jsonl")));
}

fn failed_builder_never_becomes_a_success_or_an_omitted_job(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh);
    // Existing, incomplete extracted client: fail in a required builder,
    // not in path/CLI validation. No real client, credentials or network.
    t.fixture("client/Data/Balance/ignored", "", Scratch.At { dir });
    let _, _ = capture_at(t, dir, "--offline|batch|export|--game|2|--data-dir|client|--output-dir|drafts|--fail-fast", 1);
    var raw: u8[>..] = [];
    t.check(read_file(str(dir, "/drafts/report.json"), raw));
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let report, error = json::parse(raw, nodes, decoded);
    guard report else { t.check(false, error); }
    for key in ["execution_complete", "coverage_complete"] {
        let value, ok = json::as_bool(json::member(report, key));
        t.check(ok && !value);
    }
    let jobs = json::member(report, "jobs");
    guard jobs else { t.check(false, "missing jobs"); }
    var count = 0;
    json::each(jobs) { job =>
        let name, named = json::as_string(json::member(job, "name"));
        t.check(named && name.len > 0);
        let counts = json::member(job, "counts");
        let failures, counted = json::as_i64(json::member(counts, "failures"));
        t.check(counted);
        if count == 0 { t.equal(name, "items"); t.check(failures > 0); }
        else {
            let reason, skipped = json::as_string(json::member(job, "not_run"));
            t.check(skipped && reason == "stopped after failure");
            t.equal(failures, 0);
        }
        count++;
    };
    t.check(count > 1);
    t.file_bytes_equal(str(dir, "/drafts/pages.stream"), "");
    t.file_bytes_equal(str(dir, "/drafts/pages.jsonl"), "");
}
