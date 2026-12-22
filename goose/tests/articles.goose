import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import std;
import os;
import json;

fn main() {
    var data: u8[>..] = [];
    if !read_file("goose/tests/fixtures/articles.jsonl", data) { abort("article fixtures"); }
    var count = 0;
    for line in split(data, '\n') {
        if line.len == 0 { continue; }
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { abort(err); }
        let source, ok = json::as_string(json::member(root, "text"));
        let generated, mode = json::as_bool(json::member(root, "generated"));
        let expected, valid = json::as_string(json::member(root, "error"));
        let fields = json::member(root, "fields");
        guard fields else { abort(line); }
        if !mode || !ok || !valid { abort(line); }
        var found: GemField[>..] = [];
        for attempt in 2 {
            found.clear();
            let error = project_item_article(source, found, generated);
            if expected != error { abort(str(line, " got ", error)); }
            if error.len != 0 { continue; }
            match fields.val { Obj o => { if o.count != found.len { abort(line); } }, _ => { abort(line); }, }
            for field in found {
                let value, present = json::as_string(json::member(fields, field.key));
                if !present || field.value != value { abort(line); }
            }
        }
        count++;
    }
    if count < 37 { abort("missing comparison cases"); }
}
