import knowledge from "../knowledge";
import profiling from "../profiling";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import std;
import json;
import testing;

fn review_fixture(t: Test&) {
    var rows: const u8[:][>..] = [];
    for line in split(embed_file("fixtures/review.jsonl"), '\n') {
        if line.len > 0 { rows.push(line); }
    }
    var count = 0;
    t.each(rows) { line =>
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { t.check(false, err); }
        let id = json::member(root, "identity");
        let key, has = json::as_string(json::member(root, "key"));
        if id {
            let value, error = item_identity(id);
            if value.len > 0 || find(error, "identity") < 0 { t.check(false, line); }
        } else if has {
            let caps, ok = json::as_i64(json::member(root, "caps"));
            let flags = gem_capabilities(key);
            let actual = (if flags.editable { 1 } else { 0 }) + (if flags.owned { 2 } else { 0 }) + (if flags.progression { 4 } else { 0 }) + (if flags.stat_text { 8 } else { 0 });
            if !ok || caps != actual { t.check(false, line); }
        } else {
            let article, valid = json::as_string(json::member(root, "article"));
            let ranges, invalid = json::as_string(json::member(root, "invalid_range"));
            var fields: GemField[>..] = [];
            if project_item_article(if valid { article } else { ranges }, fields, invalid).len > 0 { t.check(false, line); }
            if invalid {
                if range_error(fields, 2).len == 0 { t.check(false, line); }
            } else {
                let expected, ok = json::as_string(json::member(root, "reason"));
                let result = guided_error(article, fields);
                if !ok || (result.len == 0) != (expected.len == 0) || find(result, expected) < 0 { t.check(false, str(line, " saw ", result)); }
            }
        }
        count++;
    };
    t.check(count >= 43);
}

fn review_identity(t: Test&) {
    for raw, i in ["{\"metadata_id\":\"Metadata/A\",\"gem_effect_id\":\"Variant\"}", "{\"base_item_id\":\"Metadata/A\",\"gem_effect_id\":\"Variant\",\"skill_id\":\"Fire\"}"] {
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let fields, err = json::parse(raw, doc, decoded);
        guard fields else { t.check(false, err); }
        let lookup, issue = item_identity(fields);
        let exported, error = item_identity(fields, "Metadata/A");
        let other, mismatch = item_identity(fields, "Metadata/B");
        if lookup != "Metadata/A" || issue.len > 0 || (error.len == 0) != (i == 1) || (i == 0 && find(error, "skill_id") < 0) || mismatch.len == 0 { t.check(false, raw); }
    }
}

fn review_source_evidence(t: Test&) {
    for game_id in [1, 2] {
        for raw in ["false", "0.0", "NaN", "-1", "\"0\"", "null", "0", "1"] {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let value, err = json::parse(raw, doc, decoded);
            var cleared: const u8[:][>..] = [];
            let error = source_evidence("required_strength", value, cleared);
            if (error.len == 0) != (raw == "0" || raw == "1") || (error.len > 0 && find(error, "required_strength") < 0) || cleared.len != (if raw == "0" { 1 } else { 0 }) { t.check(false, raw); }
        }
        let armour = [GemField { "armour_min", "3" }, GemField { "armour_max", "9" }];
        if (range_error(armour, game_id).len == 0) != (game_id == 1) { t.check(false, "defence bounds"); }
    }
}
