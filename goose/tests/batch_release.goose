import std;
import os;
import json;
import binary;
import batchcheck from "../batchcheck";
import testing from "../../tools/vendor/goose-test/testing";

const PAGE = "{\"execution_complete\":true,\"coverage_complete\":false,\"jobs\":[{\"counts\":{\"pages\":1}}]}";
const DK = "e061995ce9414d4e4c8bdf885b6ec806835f51eab286a6bad348e602bf7df0b1";

fn frame(out: u8[>..]&, title: u8[:], body: u8[:]) {
    binary::write_u32le(out, title.len as u32); out.append(title);
    binary::write_u32le(out, body.len as u32); out.append(body);
}
fn test_hashes_actual_framed_bytes(t: Test&) {
    let dir = t.sandbox(); var frames = str(""); frame(frames, "A", "B");
    t.write_fixture(dir, "pages.stream", frames); t.write_fixture(dir, "report.json", PAGE);
    var out = batchcheck::Output {};
    t.equal(batchcheck::inspect(dir, true, out)[..], ""); t.equal(out.bytes, 10); t.equal(out.pages, 1);
    t.equal(batchcheck::hex(out.digest)[..], DK);
    t.equal(batchcheck::listing(out)[..], "df7e70e5021544f4834bbee64a9e3789febc4be81470df629cad6ddb03320a5c\tA\n");
}
fn test_sorts_titles_without_changing_frame_order_or_fake_local_titles(t: Test&) {
    let dir = t.sandbox(); var frames = str("");
    frame(frames, "é", "ü"); frame(frames, "", ""); frame(frames, "A", "B");
    t.write_fixture(dir, "pages.stream", frames);
    t.write_fixture(dir, "report.json", "{\"execution_complete\":true,\"jobs\":[{\"counts\":{\"pages\":3}}]}");
    var out = batchcheck::Output {}; t.equal(batchcheck::inspect(dir, true, out)[..], ""); t.equal(out.bytes, 30);
    let list = batchcheck::listing(out); let lines = split(list, '\n');
    t.truth(ends_with(lines[0], "\t")); t.truth(ends_with(lines[1], "\tA")); t.truth(ends_with(lines[2], "\té"));
}
fn test_rejects_truncation_count_mismatches_and_unsuccessful_or_unfinished_runs(t: Test&) {
    let dir = t.sandbox(); t.write_fixture(dir, "report.json", PAGE);
    for stream in ["x", "\x03\x00\x00\x00a", "\x00\x00\x00\x00\x02\x00\x00\x00x", ""] {
        t.write_fixture(dir, "pages.stream", stream);
        var bad = batchcheck::Output {}; t.truth(batchcheck::inspect(dir, false, bad).len > 0);
    }
    for report in ["", "{}", "{\"execution_complete\":false,\"jobs\":[]}", "{\"execution_complete\":true,\"jobs\":{}}", "{\"execution_complete\":true,\"jobs\":[{}]}"] { t.equal(batchcheck::count(report), -1); }
}
fn test_benchmark_controls(t: Test&) {
    var nums = [3.0, 7.0, 1.0, 1.0]; t.equal(batchcheck::median(nums[..]), 2.0);
    t.equal(batchcheck::normalized_digest(DK)[..], DK); t.equal(batchcheck::normalized_digest("hello").len, 0);
    for bad in ["--runs=0", "--runs=-3", "--max-cpu=nan", "--expect-sha256=x", "--output-dir=do-not-reuse"] {
        var opt = batchcheck::Options { mode: "bench" }; t.is_false(batchcheck::parse([bad], opt));
    }
    let s = ["--runs=1", "--max-cpu", "2", "--patch", "build", "--output-dir=keep"];
    var good = batchcheck::Options { mode: "bench" }; t.truth(batchcheck::parse(s, good));
    t.equal(good.patch, "build"); t.equal(good.directory, "keep"); t.equal(good.args[..], "--patch\x00build\x00--output-dir=keep\x00");
}
// Resource measurements must refer to the real child process, not the test driver.
fn test_child_status_is_not_masked_by_the_measurement(t: Test&) {
    var usage: i64[2] = [0; 2];
    t.equal(batchcheck::release_measure(batchcheck::z("/bin/true"), usage), 0);
    t.equal(batchcheck::release_measure(batchcheck::z("/bin/false"), usage), 1);
    t.equal(batchcheck::release_measure(batchcheck::z("/no-such-native-pypoe"), usage), 127);
}
fn test_explicit_list_cannot_replace_existing_file(t: Test&) {
    let dir = t.sandbox(); var frames = str(""); frame(frames, "A", "B");
    t.write_fixture(dir, "pages.stream", frames); t.write_fixture(dir, "report.json", PAGE);
    t.write_fixture(dir, "draft.wiki", "unchanged");
    var opt = batchcheck::Options { mode: "check", directory: str(dir), list_path: str(dir, "/draft.wiki") };
    t.equal(batchcheck::run(opt), 1); t.file_equal(opt.list_path, "unchanged");
}
