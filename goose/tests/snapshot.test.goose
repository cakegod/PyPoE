import std;
import os;
import json;
import testing;

fn poe2_uniques_snapshot(t: Test&) {
    var text: u8[>..] = [];
    if !read_file("pypoe/resources/poe2/poe2db_uniques.json", text) { t.check(false, "missing snapshot"); }
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    guard root else { t.check(false, err); }
    let count, ok = json::as_i64(json::member(root, "count"));
    let rows = json::member(root, "uniques");
    guard rows else { t.check(false, "missing uniques"); }
    var seen: i64 = 0;
    json::each(rows) { row =>
        let name, named = json::as_string(json::member(row, "name"));
        if !named || name.len == 0 { t.check(false, "missing name"); }
        seen += 1;
    };
    t.check(ok);
    t.check(seen > 0);
    t.equal(seen, count);
}
