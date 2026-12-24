import knowledge from "../../knowledge";
import profiling from "../../profiling";
import std;
import dictionary;
import os;
import main from "../..";
import formats from "../../formats";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import release from "../../release";
import source from "../../source";
import testing from "../../../tools/vendor/goose-test/testing";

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

fn test_poe1_passive_selection_formats_and_image_paths(t: Test&) { selected_passives(t); }
fn selected_passives<T>(t: T&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    var empty: const u8[:][>..] = [];
    for alt in [false, true] {
        let id = if alt { "vaal_keystone_1" } else { "lava_lash1" }; let ids = [id];
        let r = WikiRequest { "passive", 1, empty[..], ids[..], empty[..], empty[..], "", false };
        let rows = RowOptions { alternate: alt }; var out = Drafts { [], [] }; var art = Drafts { [], [] };
        passive1_export(root, "3.30.0.9.2", "English", r, rows, alt, out, null, art);
        t.equal(out.pages.len, 1); t.equal(art.pages.len, 1);
        t.equal(out.pages[0].label, str("passive_skill_", id, if alt { ".lua" } else { ".txt" })[..]);
        let hash = if alt { "d67344ee05fdb5cd4419430552608d49a975d3ed04521ba81357d1d7349efef7" } else { "cc9d2580e5826c5983ea9dee19e9ab5408b9206637a5437a88c6e474ae01988f" };
        t.equal(source::sha256_hex(out.pages[0].body)[..], hash);
        t.equal(art.pages[0].label, if alt { "DivineFlesh passive skill icon.dds" } else { "lavalash passive skill icon.dds" });
        t.truth(ends_with(art.pages[0].body, if alt { "/DivineFlesh.dds" } else { "/lavalash.dds" }));
    }
}

fn test_poe2_passive_artwork_resolution(t: Test&) {
    let dir = t.sandbox(); let icons = str(dir, "/icons"); let four_k = str(icons, "/4k"); t.truth(make_dir(icons)); t.truth(make_dir(four_k));
    t.truth(write_file(str(four_k, "/present.dds"), "fixture"));
    var out = Drafts { [], [] }; var seen = dictionary<const u8[:], const u8[:]> {};
    passive_artwork(out, seen, "present", "icons/present.dds"); passive_artwork(out, seen, "present", "icons/present.dds");
    passive_artwork(out, seen, "base", "icons/base.dds"); passive_artwork_4k(dir, out);
    t.equal(out.pages.len, 2); t.equal(out.pages[0].body, "icons/4k/present.dds"); t.equal(out.pages[1].body, "icons/base.dds");
}
