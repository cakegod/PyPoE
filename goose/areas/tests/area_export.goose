import knowledge from "../../knowledge";
import profiling from "../../profiling";
import fixtures_dat from "../../tests/fixtures_dat";
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import release from "../../release";
import source from "../../source";
import main from "../..";
import std;
import binary;
import os;
import testing from "../../../tools/vendor/goose-test/testing";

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

fn test_poe1_atlas_entry_without_flavour_text_emits_no_annotation(t: Test&) {
    let area_fields = game::layout("Id:ref|string", 8);
    var a = Fake {}; a.fake_init(8); a.fake_row();
    a.fake_text(0, 0, "TestArea"); a.fake_finish();
    let area = game::open_dat(a.data, area_fields, 8);

    let atlas_fields = game::layout("Area2:ref|self FlavourText:ref|self", 8);
    let text_fields = game::layout("Text:ref|string", 8);
    var f = Fake {}; f.fake_init(8); f.fake_row();
    f.fake_text(0, 0, "A remembered place"); f.fake_finish();
    let flavours = game::open_dat(f.data, text_fields, 8);
    for missing in [true, false] {
        var b = Fake {}; b.fake_init(16); b.fake_row();
        b.fake_ref(0, 0, 0);
        if missing { for i in 8 { b.data[12 + i] = 0xfe; } }
        b.fake_finish();
        let atlas = game::open_dat(b.data, atlas_fields, 8);
        var out = Drafts { [], [] }; var job = BatchPages { directory: "", offset: 0 };
        area1_page(area, atlas, area, flavours, area, area, area, area, area, 0, false, out, job);
        t.equal(job.pages, 1);
        t.contains(job.stream[..], "TestArea");
        t.equal(find(job.stream[..], "flavour_text") >= 0, !missing);
        t.equal(find(job.stream[..], "A remembered place") >= 0, !missing);
        t.is_false(find(job.stream[..], "spawn_weight") >= 0);
    }
}
