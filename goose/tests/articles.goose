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
