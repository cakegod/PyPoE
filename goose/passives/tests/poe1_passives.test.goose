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
import testing;
import .poe1_passives_helpers;

fn poe1_passive_batch_streams(t: Test&) { full_passives(t); }

fn poe1_passive_selection_formats_and_image_paths(t: Test&) { selected_passives(t); }

fn poe2_passive_artwork_resolution(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh); let icons = str(dir, "/icons"); let four_k = str(icons, "/4k"); t.check(make_dir(icons)); t.check(make_dir(four_k));
    t.check(write_file(str(four_k, "/present.dds"), "fixture"));
    var out = Drafts { [], [] }; var seen = dictionary<const u8[:], const u8[:]> {};
    passive_artwork(out, seen, "present", "icons/present.dds"); passive_artwork(out, seen, "present", "icons/present.dds");
    passive_artwork(out, seen, "base", "icons/base.dds"); passive_artwork_4k(dir, out);
    t.equal(out.pages.len, 2); t.equal(out.pages[0].body, "icons/4k/present.dds"); t.equal(out.pages[1].body, "icons/base.dds");
}
