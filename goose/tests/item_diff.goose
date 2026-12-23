import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import dictionary;
import std;

fn test_render_index(t: Test&) {
    let a = "{{Item\n|name = Ring\n|metadata_id = Metadata/Items/A\n}}";
    let b = "{{Item\n|name = Ring\n|metadata_id = Metadata/Items/B\n}}";
    let text = str(a, "\n\n", b, "\n");
    var drafts = profiling::ItemDrafts {};
    t.truth(drafts.index_items(text));
    t.equal(drafts.ids.len, 2);
    t.equal(drafts.ids[1], "Metadata/Items/B");
    let hit = drafts.pages.get(drafts.ids[0]);
    guard hit else { t.truth(false); return; }
    t.equal(hit, a);
}

fn test_reject_incomplete_drafts(t: Test&) {
    let a = "{{Item\n|metadata_id = Metadata/Items/A\n}}";
    let duplicate = str(a, "\n\n", a);
    for input in ["", "{{Item\n|name = Ring\n}}", "{{Item\n|metadata_id = Metadata/Items/A",
                  "{{Item\n|metadata_id = Metadata/Items/A\n|metadata_id = Metadata/Items/B\n}}", duplicate[..]] {
        var drafts = profiling::ItemDrafts {};
        t.is_false(drafts.index_items(input));
    }
}
