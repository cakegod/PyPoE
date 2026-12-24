import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import testing from "../../tools/vendor/goose-test/testing";
import std;
import json;

fn test_item_articles(t: Test&) {
    let data = embed_file("fixtures/articles.jsonl");
    var index = 0;
    var count = 0;
    for line in split(data, '\n') {
        if line.len == 0 { continue; }
        let label = str(index);
        index++;
        t.named(label) {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let root, err = json::parse(line, doc, decoded);
            guard root else { t.fail(err); }
            let source, ok = json::as_string(json::member(root, "text"));
            let generated, mode = json::as_bool(json::member(root, "generated"));
            let expected, valid = json::as_string(json::member(root, "error"));
            let fields = json::member(root, "fields");
            guard fields else { t.fail(line); }
            t.truth(mode);
            t.truth(ok);
            t.truth(valid);
            var found: GemField[>..] = [];
            for attempt in 2 {
                found.clear();
                let error = project_item_article(source, found, generated);
                t.equal(error, expected);
                if error.len != 0 { continue; }
                match fields.val {
                    Obj o => { t.equal(o.count, found.len); },
                    _ => { t.fail(line); },
                }
                for field in found {
                    let value, present = json::as_string(json::member(fields, field.key));
                    t.truth(present);
                    t.equal(field.value, value);
                }
            }
            count++;
        };
    }
    t.truth(count >= 37);
}

fn test_catalogue_fields(t: Test&) {
    var a: GemField[>..] = []; var b: GemField[>..] = [];
    t.equal(project_item_article("{{Item|static_stat1_id=a|static_stat1_value=3|static_stat2_id=b|static_stat2_value=2}}", a), "");
    t.equal(project_item_article("{{Item|static_stat2_id=a|static_stat2_value=3|static_stat1_id=b|static_stat1_value=2}}", b), "");
    t.truth(equivalent_static(a, b));
    t.equal(numbered_stat(a, "static_stat1_value"), "a");
    t.equal(numbered_stat(b, "static_stat1_value"), "b");
    b = [];
    t.equal(project_item_article("{{Item|static_stat2_id=a|static_stat2_value=4|static_stat1_id=b|static_stat1_value=2}}", b), "");
    t.is_false(equivalent_static(a, b));
    t.equal(review_kind("advanced_thaumaturgy_stat_text", "", "bonus"), "Gemling");
    t.equal(review_kind("drop_text", "edited", ""), "Preserve");
    t.equal(review_kind("level7_cost", "10", "11"), "Number");
}
