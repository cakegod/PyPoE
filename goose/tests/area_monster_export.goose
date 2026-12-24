import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import binary;
import os;
import testing from "../../tools/vendor/goose-test/testing";

fn test_area_batch_uses_raw_identity_and_preserves_hold(t: Test&) {
    var drafts = Drafts { [], [] };
    let directory = t.sandbox();
    var job = BatchPages { directory: directory, offset: 0 };
    var body = str("{{Area}}");
    area_add_page(drafts, "G1_10", body, "Review these connections", false, job);
    t.equal(drafts.pages.len, 0);
    t.equal(job.pages, 1);
    t.equal(job.held, 1);
    t.equal(job.local, 0);
    t.equal(job.manifest[..], "{\"title\": \"Area:G1~10\", \"file\": \"00001_Area_G1_10.wiki\", \"text_bytes\": 8, \"review\": \"Review these connections\"}\n");
}

fn test_monster_number_policy(t: Test&) {
    var one = str(""); var two = str("");
    monster_number(one, false, "experience_multiplier", 0, 100, true);
    monster_number(two, false, "experience_multiplier", 0, 100, false);
    t.equal(one.len, 0);
    t.equal(two[..], "|experience_multiplier            = 0.0\n");
    one.clear();
    monster_number(one, true, "speed", 830, 1000, true);
    monster_number(one, true, "experience", 100, 100, true);
    monster_number(one, true, "damage", -1, 100, true);
    t.equal(one[..], "    [\"speed\"] = \"0.83\",\n    [\"experience\"] = \"1.0\",\n    [\"damage\"] = \"-0.01\",\n");
}

// A PoE 2 patch can omit columns. Unnamed varieties are still identified by
// metadata, and the wiki title encoding must not leak into template arguments.
fn test_sparse_poe2_monster_keeps_zero_distance_and_raw_id(t: Test&) {
    let schema = game::layout("Id:ref|string MinimumAttackDistance:int", 8);
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 1);
    binary::write_i64le(raw, 8);
    binary::write_u32le(raw, 0);
    raw.resize(raw.len + 8, 0xbb);
    for c in "M_A" { raw.push(c); raw.push(0); }
    raw.resize(raw.len + 4, 0);
    let primary = game::open_dat(raw, schema, 8);
    var tables = [primary, primary, primary, primary, primary];
    var drafts = Drafts { [], [] };
    var job = BatchPages { directory: "", offset: 0 };
    monster_page(tables, 0, false, false, drafts, job);
    t.equal(job.pages, 1);
    t.contains(job.stream[..], "Monster:M~A");
    t.contains(job.stream[..], "|metadata_id                      = M_A\n");
    t.contains(job.stream[..], "|minimum_attack_distance          = 0\n");
    t.equal(drafts.pages.len, 0);
}

// These hashes come from the legacy batch's ordered length-framed title/body
// stream, not from either implementation's stdout or sanitized filenames.
fn test_pinned_area_and_monster_batch_streams(t: Test&) {
    var sources = 0;
    for game_id in [1, 2] {
        let patch = if game_id == 1 { "3.30.0.9.2" } else { "1.0.1.2.2" };
        var root: u8[>..] = [];
        if !env(if game_id == 1 { "PYPOE_TEST_CLIENT" } else { "PYPOE_TEST_POE2_CLIENT" }, root) { continue; }
        if table_build(root, "") != patch { continue; }
        sources++;
        var areas = BatchPages { directory: "", offset: 0, game: game_id };
        area_batch(root, patch, "English", game_id, areas);
        t.equal(areas.pages, if game_id == 1 { 1911 } else { 525 });
        t.equal(areas.held, if game_id == 1 { 0 } else { 4 });
        t.equal(areas.skipped, if game_id == 1 { 0 } else { 8 });
        let digest = if game_id == 1 { "d211fe363691dd75ba888b08629be5a782456805e5114f030aba915c707a448b" }
                     else { "621cf349c71d6f644ad5876926becbded8d1d33b3b67d492c03f2f6c8f6bf2a1" };
        t.equal(source::sha256_hex(areas.stream)[..], digest);
        if game_id == 1 {
            var monsters = BatchPages { directory: "", offset: 0, game: 1 };
            monster_batch(root, patch, "English", 1, monsters);
            t.equal(monsters.pages, 11016);
            t.equal(source::sha256_hex(monsters.stream)[..], "0fa4ff1d56d528bbab71b33b57c61accc5abb392985ded544f2b2d5cdc496806");
        }
    }
    if sources == 0 { t.skip("set a matching full PoE 1 or 2 test client cache to verify Python batch parity"); }
}
