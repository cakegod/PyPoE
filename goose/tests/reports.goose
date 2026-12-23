import release from "../release";
import game from "../game";
import formats from "../formats";
import storage from "../storage";
import json;
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn test_report_validation(t: Test&) {
    var rows: const u8[:][>..] = [];
    for line in split(embed_file("fixtures/reports.jsonl"), '\n') {
        if line.len > 0 { rows.push(line); }
    }
    var count = 0;
    t.each_case(rows) { line =>
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { t.fail(err); }
        let method, ok = json::as_string(json::member(root, "method"));
        let expected, valid = json::as_string(json::member(root, "message"));
        let row = json::member(root, "row");
        guard row else { t.fail(line); }
        let result = if method == "preview" { release::validate(row, "run-a", "preview") }
            else if method == "settings" { release::settings_error(row) }
            else if method == "context" { release::context_error(row, "run-a", "1.0.0.1") }
            else { release::journal_error(row, method) };
        if !ok || !valid || (expected.len == 0 && result.len != 0) || find(result, expected) < 0 { t.fail(str(line, " got ", result)); }
        count++;
    };
    t.truth(count >= 40);
}
