import release from "../release";
import json;
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn test_catalog_references(t: Test&) {
    var tests = 0;
    for line in split(embed_file("fixtures/catalog.jsonl"), '\n') {
        if line.len == 0 { continue; }
        t.context("catalog line", line) {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let root, err = json::parse(line, doc, decoded);
            guard root else { t.fail(err); }
            let count, ok = json::as_i64(json::member(root, "count"));
            let reason = release::string_field(root, "reason");
            var refs: const u8[:][>..] = [];
            let result = release::referenced_shards(release::string_field(root, "text"), count, refs);
            t.truth(ok);
            t.truth((result.len == 0) == (reason.len == 0));
            t.contains(result, reason);
            var n = 0;
            let expected = json::member(root, "expected");
            guard expected else { t.fail(line); }
            json::each(expected) { node =>
                let hash, valid = json::as_string(node);
                t.truth(valid);
                if !valid { t.fail(line); }
                t.truth(any(refs) { it == hash });
                n++;
            };
            t.equal(refs.len, n);
            tests++;
        };
    }
    t.truth(tests >= 23);
}
