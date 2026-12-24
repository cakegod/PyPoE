import std;
import os;
import batchcheck from "../batchcheck";
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";
import client_test from "./client_test";

// Build-specific release gate. The source really contains contradictory amounts:
// a complete all-mods run must fail, not silently lose these four records.
fn test_conflicting_poe1_mods_do_not_publish_partial_drafts(t: Test&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    let ids = ["MapEndgameBossBonusRarity", "LifeRegenerationAuraUniqueAmulet21", "NearbyAlliesHaveFortifyUnique__1__", "MemoryAltarContainsHarbinger"];
    let rows = [4154, 9871, 10304, 32449];
    let dir = t.sandbox();
    for row, i in rows {
        let cmd = str("--offline|mod|export|--game|1|--data-dir|", root, "|--rows|", row - 1, "|", row + 2, "|--output|attempt.txt");
        let out, err = capture_at(t, dir, cmd, 1);
        t.equal(out.len, 0); t.contains(err, "Conflicting amounts for "); t.contains(err, ids[i]);
        t.absent(str(dir, "/attempt.txt"));
    }
}

// Independent legacy oracle: hash the 43 ordered CLI files individually, then
// hash their 32-byte digests. Covers every one of the other 41,341 rows while
// bounding memory and avoiding 41,341 filesystem writes. Set the second opt-in
// only for a full corpus check rather than a normal client smoke test.
fn test_all_other_poe1_modifier_bodies(t: Test&) {
    var root = str(""); var full = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 || !env("PYPOE_TEST_FULL_MODS", full) || full != "1" {
        t.skip("requires pinned PoE 1 client and PYPOE_TEST_FULL_MODS=1"); return;
    }
    let dir = t.sandbox(); let file = str(dir, "/window.txt");
    var hashes = str(""); var checked = 0; var start = 0;
    for bound in [4154, 9871, 10304, 32449, 41345] {
        while start < bound {
            let stop = min(start + 1024, bound);
            let cmd = str("--offline|mod|export|--game|1|--data-dir|", root, "|--rows|", start, "|", stop, "|--output|window.txt");
            let _, _ = capture_at(t, dir, cmd, 0);
            var contents = str(""); t.truth(read_file(file, contents)); t.truth(delete_file(file));
            var hash: u8[32] = [0; 32]; t.truth(batchcheck::content_sha256(contents, hash) != 0); hashes.append(hash[..]);
            checked += stop - start; start = stop;
        }
        start = bound + 1;
    }
    var digest: u8[32] = [0; 32];
    t.equal(checked, 41341); t.equal(hashes.len, 43 * 32); t.truth(batchcheck::content_sha256(hashes, digest) != 0);
    t.equal(batchcheck::hex(digest)[..], "4e3c60aafc8299a8a41003460cd44b81a9fa70161ecb46eab3739d3d667b6a08");
}
