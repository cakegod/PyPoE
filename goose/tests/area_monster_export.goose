import knowledge from "../knowledge";
import profiling from "../profiling";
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
