import knowledge from "../../knowledge";
import profiling from "../../profiling";
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import release from "../../release";
import source from "../../source";
import main from "../..";
import os;
import std;
import testing from "../../../tools/vendor/goose-test/testing";

// Expected frames use retained literal wikitext for all Faridun/Necropolis
// drafts and their canonical MapKey / legacy series titles, not filenames.
fn test_pinned_map_generations_use_the_right_titles_and_rendered_bodies(t: Test&) {
    var root = str(""); let build = "3.30.0.9.2";
    if !env("PYPOE_TEST_CLIENT", root) || table_build(root, "") != build { t.skip("set PYPOE_TEST_CLIENT to the matching PoE 1 cache"); }
    let none: const u8[:][] = [];
    var req = WikiRequest { "map", 1, none, none, none, none, "", true };
    for key, i in ["Faridun", "Necropolis"] {
        var job = BatchPages { directory: "", offset: 0, game: 1 };
        var drafts = Drafts { [], [] }; var art = Drafts { [], [] };
        let options = MapOptions { series: key, by_id: true };
        map_export(root, build, "English", req, options, false, drafts, art, job);
        t.equal(drafts.pages.len, 0); t.equal(art.pages.len, 0); t.equal(job.local, 0); t.equal(job.held, 0); t.equal(job.skipped, 0);
        t.equal(job.pages, if i == 0 { 20 } else { 116 });
        t.equal(source::sha256_hex(job.stream)[..], if i == 0 { "e4a736d8ba836886f2ef607d8a76aac9d2aa4a9d5b666cf04096fc8fa58a42e2" } else { "733433fff293ba51f9d17348874105133e76d08ed1f99431f79d70139e951877" });
    }
    var current = BatchPages { directory: "", offset: 0, game: 1 };
    map_item_batch(root, build, "English", current);
    t.equal(current.pages, 20); t.contains(current.stream[..], "Covens of Umbra");
    t.equal(current.held, 0); t.equal(current.local, 0); t.equal(current.skipped, 0);
}
