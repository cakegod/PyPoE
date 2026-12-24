import std;
import os;
import batchcheck from "../../batchcheck";
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";
import client_test from "../../tests/client_test";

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
        let out, err = capture_at(t, dir, cmd, 1, "", 60000);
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
            let _, _ = capture_at(t, dir, cmd, 0, "", 60000);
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

// A failed export must neither truncate nor replace a draft already on disk.
fn test_conflict_preserves_existing_draft(t: Test&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    let ids = ["MapEndgameBossBonusRarity", "LifeRegenerationAuraUniqueAmulet21", "NearbyAlliesHaveFortifyUnique__1__", "MemoryAltarContainsHarbinger"];
    let rows = [4154, 9871, 10304, 32449];
    let dir = t.sandbox(); let file = str(dir, "/existing.wiki"); let original = "complete draft";
    t.cases(4) { i =>
        t.truth(write_file(file, original));
        let cmd = str("--offline|mod|export|--game|1|--rows|", rows[i], "|", rows[i] + 1, "|--data-dir|", root, "|--quiet|-o|existing.wiki");
        let out, err = capture_at(t, dir, cmd, 1, "", 60000);
        let stat = if i == 0 { "monster_dropped_item_rarity_+%" } else { "dummy_stat_display_nothing" };
        t.equal(out.len, 0); t.equal(err[..], str("Error: Conflicting amounts for ", stat, " in ", ids[i], "\n")[..]);
        var kept = str(""); t.truth(read_file(file, kept)); t.equal(kept[..], original);
    };
}

fn required_field(t, page: u8[:], key: u8[:]) -> u8[>..] {
    var value = str(""); var hits = 0;
    for line in split(page, '\n') {
        if line.len == 0 || line[0] != '|' { continue; }
        let k, v, ok = split_once(line[1..], '=');
        if ok && trim(k) == key { value = str(trim(v)); hits++; }
    }
    t.context("field", key) { t.equal(hits, 1); };
    return value;
}

// Five equal raw slots represent one logical description, not five copies.
fn test_repeated_equal_slots_keep_one_description(t: Test&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    let out, err = capture_at(t, t.sandbox(), str("--offline|mod|export|--game|1|--id|MapPinnacleBossBonusRarity|--data-dir|", root, "|--quiet"), 0, "", 60000);
    t.equal(err.len, 0); t.starts_with(out, "{{Mod\n");
    let description = required_field(t, out, "stat_text"); t.excludes(description, "<br>");
    let _, after1, seen1 = split_once(description, "30000%");
    let _, after2, seen2 = split_once(after1, "30000%");
    t.truth(seen1 && seen2); t.excludes(after2, "30000%");
    for i in 1..6 {
        for suffix in ["id", "min", "max"] {
            t.equal(required_field(t, out, str("stat", i, "_", suffix))[..], if suffix == "id" { "monster_dropped_item_rarity_+%" } else { "30000" });
        }
    }
}

fn test_known_price_and_zero_spawn_weight_in_export(t: Test&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    let out, err = capture_at(t, t.sandbox(), str("--offline|mod|export|--game|1|--id|Strength1|--data-dir|", root, "|--quiet"), 0, "", 60000);
    t.equal(err.len, 0);
    t.equal(required_field(t, out, "sell_price1_name")[..], "Alteration Shard");
    t.equal(required_field(t, out, "sell_price1_amount")[..], "3");
    t.equal(required_field(t, out, "spawn_weight13_tag")[..], "default");
    t.equal(required_field(t, out, "spawn_weight13_value")[..], "0");
}
