import std;
import os;
import json;

fn main() {
    var text: u8[>..] = [];
    guard read_file("pypoe/resources/poe2/poe2db_uniques.json", text) else { abort("missing snapshot"); }
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    guard root else { abort(err); }
    let count, ok = json::as_i64(json::member(root, "count"));
    let rows = json::member(root, "uniques");
    guard rows else { abort("missing uniques"); }
    var seen: i64 = 0;
    json::each(rows) { row =>
        let name, named = json::as_string(json::member(row, "name"));
        if !named || name.len == 0 { abort("missing name"); }
        seen += 1;
    };
    if !ok || seen == 0 || seen != count { abort("unexpected unique count"); }
    print("Read ", seen, " uniques");
}
