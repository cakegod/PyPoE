import json;
import std;
import os;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn decode(fields: GemField[:], expect: u8[:] = "") {
    var p = GemProgression {};
    let reason = decode_gem(fields, p);
    if reason != expect { print(reason, " for ", fields); abort(str("expected ", expect)); }
}

fn packing() {
    var p = GemProgression { count: 2 };
    p.rows.push(GemRow { "gem_levels", 1, 0, "cost_amounts", "11, 0" });
    p.rows.push(GemRow { "gem_level_text", 1, 0, "text", "[[Link|text]]; {{Template|a=b}}" });
    p.rows.push(GemRow { "gem_levels", 2, 0, "cost_amounts", "13, 2" });
    p.rows.push(GemRow { "gem_levels", 1, 0, "level_requirement", "0" });
    p.rows.push(GemRow { "gem_stats", 2, 1, "some_stat_+%", "-9" });
    p.rows.push(GemRow { "gem_stats", 0, 1, "hidden", "0" });
    var bytes:  u8[>..]       = [];
    var fields: GemField[>..] = [GemField { "name", "Gem" }, GemField { "quality_type1_stat_text", "Quality (+0.5%)" }];
    let err = pack_gem(p, fields, bytes);
    if err.len > 0 { abort(err); }
    if fields.len != 7 || gem_value(fields, "name") != "Gem" || gem_value(fields, "gem_format") != "1" || gem_value(fields, "gem_level_count") != "2" || gem_value(fields, "quality_type1_stat_text") != "Quality (+0.5%)" { abort("gem fields"); }
    if gem_value(fields, "gem_levels") != "\nlevel; field; value\n1; level_requirement; 0\n1; cost_amounts; 11, 0\n2; cost_amounts; 13, 2" { abort("sparse amounts"); }
    if gem_value(fields, "gem_stats") != "\nlevel; slot; value; stat_id\nstatic; 1; 0; hidden\n2; 1; -9; some_stat_+%" { abort("zero stat"); }
    if gem_value(fields, "gem_level_text") != "\nlevel; text\n1; [[Link|text]]; {{Template|a=b}}" { abort("literal text"); }
    decode(fields);
    var empty = GemProgression {};
    var short: GemField[>..] = [GemField { "name", "Uncut Skill Gem" }];
    if pack_gem(empty, short, bytes).len != 0 || short.len != 2 || gem_value(short, "gem_format") != "1" || gem_value(short, "name") != "Uncut Skill Gem" { abort("uncut Gem"); }
    var broken = GemProgression { count: 1 };
    broken.rows.push(GemRow { "gem_level_text", 1, 0, "text", "a\nb" });
    var target: GemField[>..] = [];
    if pack_gem(broken, target, bytes) != "gem_level_text" || target.len != 0 { abort("multiline text"); }
}

fn roundtrip(path: u8[:]) {
    var raw: u8[>..] = [];
    if !read_file(path, raw) { abort(path); }
    let text = trim_end(raw);
    if !starts_with(text, "{{Item\n|") || !ends_with(text, "\n}}") { abort(path); }
    var input:  GemField[>..] = [];
    var output: GemField[>..] = [];
    var store:  u8[>..]       = [];
    for part in split(text[8..text.len - 3], "\n|") {
        let key, raw_value, ok = split_once(part, " =");
        if !ok { abort(path); }
        let value = if starts_with(raw_value, " ") { raw_value[1..] } else { raw_value };
        let f = GemField { key, value };
        input.push(f);
        if !gem_table_field(key) && key != "gem_level_count" && key != "gem_fixed_level" && key != "gem_format" { output.push(f); }
    }
    var p = GemProgression {};
    let reason = decode_gem(input, p);
    if reason.len > 0 { print(path); abort(reason); }
    let error = pack_gem(p, output, store);
    if error.len > 0 { abort(error); }
    let draft = gem_format_fields(output);
    if draft != text {
        for c, i in draft { if i >= text.len || c != text[i] { print(i, " ", draft[max(0, i - 16)..min(i + 45, draft.len)]); break; } }
        abort(path);
    }
}

fn main() {
    markup();
    packing();
    for path in args()[1..] { roundtrip(path); }
    let bad = [
        GemField { "gem_format", "4" },
        GemField { "gem_format", "2" },
        GemField { "gem_stats", "level;slot;value;stat_id\nstatic;1;0.5;flag" },
        GemField { "gem_static", "field;value\ncost_amounts;1,0.5" },
        GemField { "gem_levels", "level;field;value\n1;level_requirement;1.4" },
        GemField { "gem_level_count", "201" },
        GemField { "level1_stat_text", "old" },
        GemField { "gem_levels", "level;field;value\n1;duration;1\n1;duration;2" },
        GemField { "gem_levels", "level;field;value\n1;unknown;1" },
        GemField { "gem_levels", "level;field;value\n1;duration;1e9999" },
        GemField { "gem_levels", "level;field;value\n1;duration;" },
        GemField { "gem_level_text", "level;text\n2;outside" },
        GemField { "gem_level_text", "level;text\n1;one\n1;two" },
        GemField { "gem_stats", "level;slot;value;stat_id\n1;1;0;a\n1;3;0;b" },
        GemField { "gem_stats", "level;slot;value;stat_id\n1;1;0;a\n1;1;0;b" },
        GemField { "gem_stats", "level;slot;value;stat_id\n1;1;0;a\n1;2;0;a" },
        GemField { "gem_stats", "level;slot;value;stat_id\nlevel;slot;value;stat_id" },
        GemField { "gem_quality_stats", "quality_type;slot;value;stat_id\n2;1;0;a" },
    ];
    for version in ["1", "3"] {
        for field in bad {
            let args = [GemField { "gem_format", version }, GemField { "gem_level_count", "1" }];
            if field.key == "gem_format" { args[0] = field; decode(args, field.key); }
            else if field.key == "gem_level_count" { args[1] = field; decode(args, field.key); }
            else { decode([args[0], args[1], field], field.key); }
        }
    }
    decode([GemField { "gem_level_count", "1" }], "gem_format");
    let header = "stat_id\nlevel; slot; value\n";
    for bad in ["1;1;2", "flag\n0;1;0", "flag\nstatic;1;", "flag\nother\n1;1;0", "flag"] {
        let raw = str(header, bad);
        var p = GemProgression {};
        if grouped_stats(raw, p) { abort("accepted invalid grouped stat"); }
    }
    var old = GemProgression {};
    if !grouped_stats("stat_id\nlevel;slot;value\nflag\nstatic;1;0", old) || old.rows.len != 1 { abort("legacy stats"); }
    let row = old.rows[0];
    if row.group != 0 || row.slot != 1 || row.key != "flag" || row.value != "0" { abort("legacy stat identity"); }
    let input = [
        GemField { "gem_format", "3" },
        GemField { "gem_level_count", "20" },
        GemField { "gem_stats", "level;slot;value;stat_id\n2;2;4;cold\nstatic;1;0;flag\n2;1;-3;fire" },
        GemField { "gem_level_text", "level;text\n1; A<br> sentence; literal<br>" },
        GemField { "gem_levels", "level;field;value\n1;level_requirement;0" },
    ];
    var p = GemProgression {};
    let err = decode_gem(input, p);
    if err.len > 0 { abort(err); }
    if p.count != 20 || p.rows.len != 5 { abort("sparse levels"); }
    for id, i in ["flag", "fire", "cold"] {
        let r = p.rows[i + 1];
        if r.key != id || r.group != [0, 2, 2][i] || r.slot != [1, 1, 2][i] || r.value != ["0", "-3", "4"][i] { abort("ordered stats"); }
    }
    if p.rows[4].value != "A<br> sentence; literal<br>" { abort("level text"); }
    let fixed = [
        GemField { "gem_format", "1" }, GemField { "gem_level_count", "1" }, GemField { "gem_fixed_level", "14" },
        GemField { "gem_levels", "level;field;value\n14;level_requirement;58" },
        GemField { "gem_stats", "level;slot;value;stat_id\n14;1;1;flag" },
    ];
    var sole = GemProgression {};
    if decode_gem(fixed, sole).len != 0 || sole.count != 1 || sole.fixed != 14 || sole.rows.len != 2 { abort("fixed level"); }
    for r in sole.rows { if r.group != 14 { abort("renumbered fixed level"); } }
    if sole.rows[0].key != "level_requirement" || sole.rows[0].value != "58" || sole.rows[1].key != "flag" || sole.rows[1].value != "1" { abort("fixed fields"); }
    var store:  u8[>..]       = [];
    var packed: GemField[>..] = [];
    if pack_gem(sole, packed, store).len != 0 || gem_value(packed, "gem_level_count") != "1" { abort("fixed count"); }
    decode(packed);
    var wrong = GemProgression { count: 1, fixed: 14 };
    wrong.rows.push(GemRow { "gem_levels", 1, 0, "level_requirement", "58" });
    var reject: GemField[>..] = [];
    if pack_gem(wrong, reject, store) != "gem_levels" { abort("wrong sole level"); }
    for value in ["0", "201", "12"] {
        fixed[2].value = value;
        decode(fixed, if value == "12" { "gem_levels" } else { "gem_fixed_level" });
    }
    fixed[2].value = "14";
    decode([fixed[0], fixed[1], fixed[2], GemField { "gem_min_level", "2" }], "gem_fixed_level");
    fixed[1].value = "2";
    decode(fixed, "gem_fixed_level");
}

fn markup() {
    var count = 0;
    for line in split(embed_file("../../.cache/goose/gem-fields.jsonl"), '\n') {
        if line.len == 0 { continue; }
        var doc:   json::Node[>..] = [];
        var bytes: u8[>..]         = [];
        let root, error = json::parse(line, doc, bytes);
        guard root else { abort(error); }
        let source = json::member(root, "fields");
        guard source else { abort(line); }
        let expected, valid = json::as_string(json::member(root, "expected"));
        var input: GemField[>..] = [];
        json::each(source) { entry =>
            let value, ok = json::as_string(entry);
            if !ok { abort(line); }
            input.push(GemField { entry.key, value });
        };
        let article = gem_format_fields(input);
        if !valid || article != expected { abort(str(line, " saw ", article)); }
        var reversed: GemField[>..] = [];
        for i in input.len { reversed.push(input[input.len - 1 - i]); }
        if gem_format_fields(reversed) != expected { abort(line); }
        if gem_value(input, "gem_format") == "3" {
            var p = GemProgression {};
            if decode_gem(input, p).len != 0 || p.count != 20 { abort(line); }
            var slot = 0;
            for row in p.rows {
                if row.table == "gem_level_text" && (row.group != 1 || row.value != "A<br> sentence; literal<br>") { abort(line); }
                if row.table != "gem_stats" { continue; }
                if row.key != ["flag", "fire", "cold"][slot] || row.value != ["0", "-3", "4"][slot] || row.group != [0, 2, 2][slot] { abort(line); }
                slot++;
            }
            if slot != 3 || p.rows.len != 5 { abort(line); }
        }
        count++;
    }
    if count != 8 { abort("missing gem markup"); }
    decode([GemField { "gem_level_count", "1" }], "gem_format");
}
