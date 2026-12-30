import std;
import os;
import json;
import binary;
import batchcheck from "../batchcheck";
import testing;
import .batch_release_helpers;
fn hashes_actual_framed_bytes(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh); var frames = str(""); frame(frames, "A", "B");
    t.fixture("pages.stream", frames, Scratch.At { dir }); t.fixture("report.json", PAGE, Scratch.At { dir });
    var out = batchcheck::Output {};
    t.equal(batchcheck::inspect(dir, true, out)[..], ""); t.equal(out.bytes, 10); t.equal(out.pages, 1);
    t.equal(batchcheck::hex(out.digest)[..], DK);
    t.equal(batchcheck::listing(out)[..], "df7e70e5021544f4834bbee64a9e3789febc4be81470df629cad6ddb03320a5c\tA\n");
}
fn sorts_titles_without_changing_frame_order_or_fake_local_titles(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh); var frames = str("");
    frame(frames, "é", "ü"); frame(frames, "", ""); frame(frames, "A", "B");
    t.fixture("pages.stream", frames, Scratch.At { dir });
    t.fixture("report.json", "{\"execution_complete\":true,\"jobs\":[{\"counts\":{\"pages\":3}}]}", Scratch.At { dir });
    var out = batchcheck::Output {}; t.equal(batchcheck::inspect(dir, true, out)[..], ""); t.equal(out.bytes, 30);
    let list = batchcheck::listing(out); let lines = split(list, '\n');
    t.check(ends_with(lines[0], "\t")); t.check(ends_with(lines[1], "\tA")); t.check(ends_with(lines[2], "\té"));
}
fn rejects_truncation_count_mismatches_and_unsuccessful_or_unfinished_runs(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh); t.fixture("report.json", PAGE, Scratch.At { dir });
    for stream in ["x", "\x03\x00\x00\x00a", "\x00\x00\x00\x00\x02\x00\x00\x00x", ""] {
        t.fixture("pages.stream", stream, Scratch.At { dir });
        var bad = batchcheck::Output {}; t.check(batchcheck::inspect(dir, false, bad).len > 0);
    }
    for report in ["", "{}", "{\"execution_complete\":false,\"jobs\":[]}", "{\"execution_complete\":true,\"jobs\":{}}", "{\"execution_complete\":true,\"jobs\":[{}]}"] { t.equal(batchcheck::count(report), -1); }
}
fn benchmark_controls(t: Test&) {
    var nums = [3.0, 7.0, 1.0, 1.0]; t.equal(batchcheck::median(nums[..]), 2.0);
    t.equal(batchcheck::normalized_digest(DK)[..], DK); t.equal(batchcheck::normalized_digest("hello").len, 0);
    for bad in ["--runs=0", "--runs=-3", "--max-cpu=nan", "--expect-sha256=x", "--output-dir=do-not-reuse"] {
        var opt = batchcheck::Options { mode: "bench" }; t.check(!(batchcheck::parse([bad], opt)));
    }
    let s = ["--runs=1", "--max-cpu", "2", "--patch", "build", "--output-dir=keep"];
    var good = batchcheck::Options { mode: "bench" }; t.check(batchcheck::parse(s, good));
    t.equal(good.patch, "build"); t.equal(good.directory, "keep"); t.equal(good.args[..], "--patch\x00build\x00--output-dir=keep\x00");
}
// Resource measurements must refer to the real child process, not the test driver.
fn child_status_is_not_masked_by_the_measurement(t: Test&) {
    var usage: i64[2] = [0; 2];
    t.equal(batchcheck::release_measure(batchcheck::z("/bin/true"), usage), 0);
    t.equal(batchcheck::release_measure(batchcheck::z("/bin/false"), usage), 1);
    t.equal(batchcheck::release_measure(batchcheck::z("/no-such-native-pypoe"), usage), 127);
}
fn explicit_list_cannot_replace_existing_file(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh); var frames = str(""); frame(frames, "A", "B");
    t.fixture("pages.stream", frames, Scratch.At { dir }); t.fixture("report.json", PAGE, Scratch.At { dir });
    t.fixture("draft.wiki", "unchanged", Scratch.At { dir });
    var opt = batchcheck::Options { mode: "check", directory: str(dir), list_path: str(dir, "/draft.wiki") };
    t.equal(batchcheck::run(opt), 1); t.file_bytes_equal(opt.list_path, "unchanged");
}
