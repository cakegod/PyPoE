import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import std;
import json;
fn main() {
    var count = 0;
    for line in split(embed_file("../../.cache/goose/review.jsonl"), '\n') {
        if line.len == 0 { continue; }
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { abort(err); }
        let id = json::member(root, "identity");
        let key, has = json::as_string(json::member(root, "key"));
        if id {
            let value, error = item_identity(id);
            if value.len > 0 || find(error, "identity") < 0 { abort(line); }
        } else if has {
            let caps, ok = json::as_i64(json::member(root, "caps"));
            let flags = gem_capabilities(key);
            let actual = (if flags.editable { 1 } else { 0 }) + (if flags.owned { 2 } else { 0 }) + (if flags.progression { 4 } else { 0 }) + (if flags.stat_text { 8 } else { 0 });
            if !ok || caps != actual { abort(line); }
        } else {
            let article, valid = json::as_string(json::member(root, "article"));
            let ranges, invalid = json::as_string(json::member(root, "invalid_range"));
            var fields: GemField[>..] = [];
            if project_item_article(if valid { article } else { ranges }, fields, invalid).len > 0 { abort(line); }
            if invalid {
                if range_error(fields, 2).len == 0 { abort(line); }
            } else {
                let expected, ok = json::as_string(json::member(root, "reason"));
                let result = guided_error(article, fields);
                if !ok || (result.len == 0) != (expected.len == 0) || find(result, expected) < 0 { abort(str(line, " saw ", result)); }
            }
        }
        count++;
    }
    if count < 43 { abort("missing cases"); }
    for raw, i in ["{\"metadata_id\":\"Metadata/A\",\"gem_effect_id\":\"Variant\"}", "{\"base_item_id\":\"Metadata/A\",\"gem_effect_id\":\"Variant\",\"skill_id\":\"Fire\"}"] {
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let fields, err = json::parse(raw, doc, decoded);
        guard fields else { abort(err); }
        let lookup, issue = item_identity(fields);
        let exported, error = item_identity(fields, "Metadata/A");
        let other, mismatch = item_identity(fields, "Metadata/B");
        if lookup != "Metadata/A" || issue.len > 0 || (error.len == 0) != (i == 1) || (i == 0 && find(error, "skill_id") < 0) || mismatch.len == 0 { abort(raw); }
    }
    for game_id in [1, 2] {
        for raw in ["false", "0.0", "NaN", "-1", "\"0\"", "null", "0", "1"] {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let value, err = json::parse(raw, doc, decoded);
            var cleared: const u8[:][>..] = [];
            let error = source_evidence("required_strength", value, cleared);
            if (error.len == 0) != (raw == "0" || raw == "1") || (error.len > 0 && find(error, "required_strength") < 0) || cleared.len != (if raw == "0" { 1 } else { 0 }) { abort(raw); }
        }
        let armour = [GemField { "armour_min", "3" }, GemField { "armour_max", "9" }];
        if (range_error(armour, game_id).len == 0) != (game_id == 1) { abort("defence bounds"); }
    }
}
