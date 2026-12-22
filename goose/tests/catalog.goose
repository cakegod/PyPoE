import release from "../release";
import json;
import std;
fn main() {
    var tests = 0;
    for line in split(embed_file("../../.cache/goose/catalog.jsonl"), '\n') {
        if line.len == 0 { continue; }
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { abort(err); }
        let count, ok = json::as_i64(json::member(root, "count"));
        let reason = release::string_field(root, "reason");
        var refs: const u8[:][>..] = [];
        let result = release::referenced_shards(release::string_field(root, "text"), count, refs);
        if !ok || (result.len == 0) != (reason.len == 0) || find(result, reason) < 0 { abort(str(line, " saw ", result)); }
        var n = 0;
        let expected = json::member(root, "expected");
        guard expected else { abort(line); }
        json::each(expected) { node =>
            let hash, valid = json::as_string(node);
            if !valid || !(any(refs) { it == hash }) { abort(line); }
            n++;
        };
        if refs.len != n { abort(line); }
        tests++;
    }
    if tests < 23 { abort("missing directories"); }
}
