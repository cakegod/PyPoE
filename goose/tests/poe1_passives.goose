import std;
import os;
import main from "..";
import formats from "../formats";
import game from "../game";
import gems from "../gems";
import storage from "../storage";
import release from "../release";
import source from "../source";
import testing from "../../tools/vendor/goose-test/testing";

fn test_poe1_passive_batch_streams(t: Test&) { full_passives(t); }

// Entire legacy batch output, including row selection, per-class stat slots,
// both builds of skill trees, aliases, icon transforms and every byte of text.
fn full_passives<T>(t: T&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    for alt in [false, true] {
        var job = BatchPages { directory: "", offset: 0, game: 1 };
        passive1_batch(root, "3.30.0.9.2", "English", alt, job);
        t.equal(job.pages, if alt { 381 } else { 6220 }); t.equal(job.held, 0); t.equal(job.local, 0);
        t.equal(job.skipped, if alt { 0 } else { 27 });
        t.equal(job.stream.len, if alt { 203454 } else { 4814317 });
        let hash = if alt { "7db55d4533dd5f06c911cc0999cd60446eb39716e44ac7616111255dad281e5b" } else { "b0d96ebb23b8510d189bd450efac2d78683bb403046e98b7373f1f04c6e02b87" };
        t.equal(source::sha256_hex(job.stream)[..], hash);
    }
}
