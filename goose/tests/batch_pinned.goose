import std;
import os;
import json;
import game from "../game";
import source from "../source";
import process from "../../tools/vendor/goose-test/process";
import testing from "../../tools/vendor/goose-test/testing";
import client_test from "./client_test";

// A release artifact is more than a page count: the first digest covers
// ordered destination and body bytes, the second names and review/local flags.
fn test_pinned_complete_poe2_batch(t: Test&) {
    let patch = "1.0.1.2.2";
    var client = str("");
    if !env("PYPOE_TEST_POE2_CLIENT", client) { t.skip("set a full pinned PoE 2 cache to verify the ordered release"); }
    if !starts_with(client, "/") {
        var repo = str(""); t.truth(env("PYPOE_TEST_REPO", repo));
        let absolute = str(repo, "/", client); client = str(absolute);
    }
    var manifest = str("");
    if !read_file(str(client, "/manifest.json"), manifest) { t.skip("no client cache manifest"); }
    var nodes: json::Node[>..] = []; var text = str("");
    let src, err = json::parse(manifest, nodes, text); guard src else { t.fail(err); }
    let version, valid = json::as_string(json::member(src, "patch"));
    if !valid || version != patch { t.skip("this fixture pins 1.0.1.2.2"); }
    let dir = t.sandbox();
    let result, _ = capture_at(t, dir, str("--offline|batch|export|--game|2|--data-dir|", client, "|--patch|", patch, "|--output-dir|drafts"), 0);
    t.contains(result, "WROTE 31187 pages STREAM_BYTES 24682403");
    var bytes = str("");
    t.truth(read_file(str(dir, "/drafts/pages.stream"), bytes)); t.equal(bytes.len, 24682403);
    t.equal(source::sha256_hex(bytes)[..], "c282af2e01fb68917fd4c23c210d3e981a1a299858d8cf262e207499cfb4c784");
    bytes.clear(); t.truth(read_file(str(dir, "/drafts/pages.jsonl"), bytes)); t.equal(bytes.len, 4157532);
    t.equal(source::sha256_hex(bytes)[..], "88f8bd61025703aa5cec9b4e45c49b4ec7dab307376a44ae8812a0d3cd77b706");
    bytes.clear(); t.truth(read_file(str(dir, "/drafts/report.json"), bytes));
    t.contains(bytes, "\"execution_complete\":true"); t.contains(bytes, "\"coverage_complete\":false");
    t.contains(bytes, "\"excluded\":[\"skill gems\"]");
}
