import release from "../release";
import json;
import std;
fn main() {
    var count = 0;
    for line in split(embed_file("../../.cache/goose/reports.jsonl"), '\n') {
        if line.len == 0 { continue; }
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { abort(err); }
        let method, ok = json::as_string(json::member(root, "method"));
        let expected, valid = json::as_string(json::member(root, "message"));
        let row = json::member(root, "row");
        guard row else { abort(line); }
        let result = if method == "preview" { release::validate(row, "run-a", "preview") }
            else if method == "settings" { release::settings_error(row) }
            else if method == "context" { release::context_error(row, "run-a", "1.0.0.1") }
            else { release::journal_error(row, method) };
        if !ok || !valid || (expected.len == 0 && result.len != 0) || find(result, expected) < 0 { abort(str(line, " got ", result)); }
        count++;
    }
    if count < 40 { abort("missing report cases"); }
}
