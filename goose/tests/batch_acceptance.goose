import std;
import os;
import json;
import process from "../../tools/vendor/goose-test/process";
import testing from "../../tools/vendor/goose-test/testing";
import client_test from "./client_test";

// The public CLI is the boundary: the tests do not inject mock builders or
// assume how a failed native projector was isolated.
fn test_refuses_to_change_an_existing_output(t: Test&) {
    let dir = t.sandbox();
    t.write_fixture(dir, "client/Data/Balance/ignored", "");
    t.write_fixture(dir, "drafts/editor.wiki", "editor-owned\n");
    let _, err = capture_at(t, dir, "--offline|batch|export|--game|2|--data-dir|client|--output-dir|drafts", 1);
    t.contains(err, "empty");
    t.file_equal(str(dir, "/drafts/editor.wiki"), "editor-owned\n");
    t.absent(str(dir, "/drafts/report.json"));
    t.absent(str(dir, "/drafts/pages.stream"));
    t.absent(str(dir, "/drafts/pages.jsonl"));
}

fn test_failed_builder_never_becomes_a_success_or_an_omitted_job(t: Test&) {
    let dir = t.sandbox();
    // Existing, incomplete extracted client: fail in a required builder,
    // not in path/CLI validation. No real client, credentials or network.
    t.write_fixture(dir, "client/Data/Balance/ignored", "");
    let _, _ = capture_at(t, dir, "--offline|batch|export|--game|2|--data-dir|client|--output-dir|drafts|--fail-fast", 1);
    var raw: u8[>..] = [];
    t.truth(read_file(str(dir, "/drafts/report.json"), raw));
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let report, error = json::parse(raw, nodes, decoded);
    guard report else { t.fail(error); }
    for key in ["execution_complete", "coverage_complete"] {
        let value, ok = json::as_bool(json::member(report, key));
        t.truth(ok && !value);
    }
    let jobs = json::member(report, "jobs");
    guard jobs else { t.fail("missing jobs"); }
    var count = 0;
    json::each(jobs) { job =>
        let name, named = json::as_string(json::member(job, "name"));
        t.truth(named && name.len > 0);
        let counts = json::member(job, "counts");
        let failures, counted = json::as_i64(json::member(counts, "failures"));
        t.truth(counted);
        if count == 0 { t.equal(name, "items"); t.truth(failures > 0); }
        else {
            let reason, skipped = json::as_string(json::member(job, "not_run"));
            t.truth(skipped && reason == "stopped after failure");
            t.equal(failures, 0);
        }
        count++;
    };
    t.truth(count > 1);
    t.file_equal(str(dir, "/drafts/pages.stream"), "");
    t.file_equal(str(dir, "/drafts/pages.jsonl"), "");
}
