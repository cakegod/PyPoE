import json;
import std;
import os;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn decode<T>(t: T&, fields: GemField[:], expected: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) {
    var p = GemProgression {};
    let reason = decode_gem(fields, p);
    t.equal(reason, expected, file, line);
}

fn test_packing(t: Test&) {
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
    t.equal(err, "");
    t.equal(fields.len, 7);
    t.equal(gem_value(fields, "name"), "Gem");
    t.equal(gem_value(fields, "gem_format"), "1");
    t.equal(gem_value(fields, "gem_level_count"), "2");
    t.equal(gem_value(fields, "quality_type1_stat_text"), "Quality (+0.5%)");
    t.equal(gem_value(fields, "gem_levels"), "\nlevel; field; value\n1; level_requirement; 0\n1; cost_amounts; 11, 0\n2; cost_amounts; 13, 2");
    t.equal(gem_value(fields, "gem_stats"), "\nlevel; slot; value; stat_id\nstatic; 1; 0; hidden\n2; 1; -9; some_stat_+%");
    t.equal(gem_value(fields, "gem_level_text"), "\nlevel; text\n1; [[Link|text]]; {{Template|a=b}}");
    decode(t, fields);
    var empty = GemProgression {};
    var short: GemField[>..] = [GemField { "name", "Uncut Skill Gem" }];
    t.equal(pack_gem(empty, short, bytes), "");
    t.equal(short.len, 2);
    t.equal(gem_value(short, "gem_format"), "1");
    t.equal(gem_value(short, "name"), "Uncut Skill Gem");
    var broken = GemProgression { count: 1 };
    broken.rows.push(GemRow { "gem_level_text", 1, 0, "text", "a\nb" });
    var target: GemField[>..] = [];
    t.equal(pack_gem(broken, target, bytes), "gem_level_text");
    t.equal(target.len, 0);
}

fn test_markup(t: Test&) {
    var rows: (const u8[:])[>..] = [];
    for line in split(embed_file("fixtures/gem-fields.jsonl"), '\n') {
        if line.len > 0 { rows.push(line); }
    }
    t.equal(rows.len, 8);
    t.cases(rows.len) { index =>
        let line = rows[index];
        var doc:   json::Node[>..] = [];
        var bytes: u8[>..]         = [];
        let root, error = json::parse(line, doc, bytes);
        guard root else { t.fail(error); }
        let source = json::member(root, "fields");
        guard source else { t.fail(line); }
        let expected, valid = json::as_string(json::member(root, "expected"));
        var fields_ok = true;
        var input: GemField[>..] = [];
        json::each(source) { entry =>
            let value, ok = json::as_string(entry);
            if !ok { fields_ok = false; }
            else { input.push(GemField { entry.key, value }); }
        };
        t.truth(fields_ok);
        let article = gem_format_fields(input);
        t.context("row", line) {
            t.truth(valid);
            t.equal(article, expected);
        };
        var reversed: GemField[>..] = [];
        for i in input.len { reversed.push(input[input.len - 1 - i]); }
        t.equal(gem_format_fields(reversed), expected);
        if gem_value(input, "gem_format") == "3" {
            var p = GemProgression {};
            t.equal(decode_gem(input, p), "");
            t.equal(p.count, 20);
            var slot = 0;
            for row in p.rows {
                if row.table == "gem_level_text" {
                    t.equal(row.group, 1);
                    t.equal(row.value, "A<br> sentence; literal<br>");
                }
                if row.table != "gem_stats" { continue; }
                t.equal(row.key, ["flag", "fire", "cold"][slot]);
                t.equal(row.value, ["0", "-3", "4"][slot]);
                t.equal(row.group, [0, 2, 2][slot]);
                slot++;
            }
            t.equal(slot, 3);
            t.equal(p.rows.len, 5);
        }
    };
}

fn test_invalid_fields(t: Test&) {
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
        var case_index = 0;
        for field in bad {
            let label = str("v", version, "_", case_index);
            case_index++;
            t.named(label) {
                let args = [GemField { "gem_format", version }, GemField { "gem_level_count", "1" }];
                if field.key == "gem_format" { args[0] = field; decode(t, args, field.key); }
                else if field.key == "gem_level_count" { args[1] = field; decode(t, args, field.key); }
                else { decode(t, [args[0], args[1], field], field.key); }
            };
        }
    }
}

fn test_missing_format(t: Test&) {
    decode(t, [GemField { "gem_level_count", "1" }], "gem_format");
}

fn test_invalid_grouped_stats(t: Test&) {
    let header = "stat_id\nlevel; slot; value\n";
    t.each_case(["1;1;2", "flag\n0;1;0", "flag\nstatic;1;", "flag\nother\n1;1;0", "flag"]) { bad =>
        let raw = str(header, bad);
        var p = GemProgression {};
        t.equal(grouped_stats(raw, p), false);
    };
}

fn test_legacy_grouped_stats(t: Test&) {
    var old = GemProgression {};
    t.equal(grouped_stats("stat_id\nlevel;slot;value\nflag\nstatic;1;0", old), true);
    t.equal(old.rows.len, 1);
    let row = old.rows[0];
    t.equal(row.group, 0);
    t.equal(row.slot, 1);
    t.equal(row.key, "flag");
    t.equal(row.value, "0");
}

fn test_sparse_levels(t: Test&) {
    let input = [
        GemField { "gem_format", "3" },
        GemField { "gem_level_count", "20" },
        GemField { "gem_stats", "level;slot;value;stat_id\n2;2;4;cold\nstatic;1;0;flag\n2;1;-3;fire" },
        GemField { "gem_level_text", "level;text\n1; A<br> sentence; literal<br>" },
        GemField { "gem_levels", "level;field;value\n1;level_requirement;0" },
    ];
    var p = GemProgression {};
    t.equal(decode_gem(input, p), "");
    t.equal(p.count, 20);
    t.equal(p.rows.len, 5);
    for id, i in ["flag", "fire", "cold"] {
        t.named(id) {
            let r = p.rows[i + 1];
            t.equal(r.key, id);
            t.equal(r.group, [0, 2, 2][i]);
            t.equal(r.slot, [1, 1, 2][i]);
            t.equal(r.value, ["0", "-3", "4"][i]);
        };
    }
    t.equal(p.rows[4].value, "A<br> sentence; literal<br>");
}

fn test_fixed_levels(t: Test&) {
    let fixed = [
        GemField { "gem_format", "1" }, GemField { "gem_level_count", "1" }, GemField { "gem_fixed_level", "14" },
        GemField { "gem_levels", "level;field;value\n14;level_requirement;58" },
        GemField { "gem_stats", "level;slot;value;stat_id\n14;1;1;flag" },
    ];
    var sole = GemProgression {};
    t.equal(decode_gem(fixed, sole), "");
    t.equal(sole.count, 1);
    t.equal(sole.fixed, 14);
    t.equal(sole.rows.len, 2);
    for r in sole.rows { t.equal(r.group, 14); }
    t.equal(sole.rows[0].key, "level_requirement");
    t.equal(sole.rows[0].value, "58");
    t.equal(sole.rows[1].key, "flag");
    t.equal(sole.rows[1].value, "1");
    var store:  u8[>..]       = [];
    var packed: GemField[>..] = [];
    t.equal(pack_gem(sole, packed, store), "");
    t.equal(gem_value(packed, "gem_level_count"), "1");
    decode(t, packed);
    var wrong = GemProgression { count: 1, fixed: 14 };
    wrong.rows.push(GemRow { "gem_levels", 1, 0, "level_requirement", "58" });
    var reject: GemField[>..] = [];
    t.equal(pack_gem(wrong, reject, store), "gem_levels");
    for value in ["0", "201", "12"] {
        t.named(value) {
            fixed[2].value = value;
            decode(t, fixed, if value == "12" { "gem_levels" } else { "gem_fixed_level" });
        };
    }
    fixed[2].value = "14";
    decode(t, [fixed[0], fixed[1], fixed[2], GemField { "gem_min_level", "2" }], "gem_fixed_level");
    fixed[1].value = "2";
    decode(t, fixed, "gem_fixed_level");
}

fn roundtrip<T>(t: T&, path: u8[:]) {
    var raw: u8[>..] = [];
    if !read_file(path, raw) { t.fail(path); }
    let text = trim_end(raw);
    if !starts_with(text, "{{Item\n|") || !ends_with(text, "\n}}") { t.fail(path); }
    var input:  GemField[>..] = [];
    var output: GemField[>..] = [];
    var store:  u8[>..]       = [];
    for part in split(text[8..text.len - 3], "\n|") {
        let name, raw_value, ok = split_once(part, '=');
        let key = trim_end(name);
        if !ok { t.fail(path); }
        let value = if starts_with(raw_value, " ") { raw_value[1..] } else { raw_value };
        let f = GemField { key, value };
        input.push(f);
        if !gem_table_field(key) && key != "gem_level_count" && key != "gem_fixed_level" && key != "gem_format" { output.push(f); }
    }
    if gem_value(input, "gem_format").len == 0 {
        t.bytes_equal(wiki_item(input), text);
        return;
    }
    var p = GemProgression {};
    let reason = decode_gem(input, p);
    t.equal(reason, "");
    let error = pack_gem(p, output, store);
    t.equal(error, "");
    let draft = gem_format_fields(output);
    if draft != text {
        t.context("path", path) { t.bytes_equal(draft, text); };
    }
}

fn test_roundtrip_paths(t: Test&) {
    var list: u8[>..] = [];
    if !env("PYPOE_GEM_FORMAT_PATHS", list) || list.len == 0 {
        t.skip("external .wiki roundtrip paths not set in PYPOE_GEM_FORMAT_PATHS");
    }
    var paths: (const u8[:])[>..] = [];
    for line in split(list, '\n') { if line.len > 0 { paths.push(line); } }
    if paths.len == 0 { t.skip("no external .wiki roundtrip paths in PYPOE_GEM_FORMAT_PATHS"); }
    t.cases(paths.len) { i => roundtrip(t, paths[i]); };
}

fn test_wiki_gem(t: Test&) {
    var page = SkillPage {};
    page.field("name", "Example");
    page.field("skill_section1_text", "[[Fire|Flame]]\nBurns");
    page.progression.count = 1;
    page.progression.fixed = 11;
    page.progression.rows.push(GemRow { "gem_levels", 11, 0, "cost_amounts", "0,2" });
    page.progression.rows.push(GemRow { "gem_stats", 11, 1, "damage", "-3" });
    t.truth(page.pack());
    let body = wiki_gem(page);
    t.truth(find(body, "|name                                    = Example\n") >= 0);
    t.truth(find(body, "|stat_text                               = [[Fire|Flame]]<br>Burns\n") >= 0);
    t.truth(find(body, "|level1                                  = 11\n") >= 0);
    t.truth(find(body, "|level1_cost_amounts                     = 0,2\n") >= 0);
    t.truth(find(body, "|level1_stat1_id                         = damage\n") >= 0);
    t.truth(find(body, "|level1_stat1_value                      = -3\n") >= 0);
    t.is_false(find(body, "|gem_") >= 0);
}

fn test_wiki_sections(t: Test&) {
    var page = SkillPage {};
    page.field("active_skill_name", "Prism");
    page.field("skill_section1_text", "Hot");
    page.field("skill_section2_name", "Pulse");
    page.field("skill_section2_text", "Cold\nWave");
    page.progression.count = 2;
    t.truth(page.pack());
    let body = wiki_gem(page);
    t.truth(find(body, "<big>{{c|gem|Prism}}</big><br>Hot<br><br><big>{{c|gem|Pulse}}</big><br>Cold<br>Wave") >= 0);
    t.equal(find(body, "skill_section"), -1);
    t.equal(find(body, "max_level"), -1);
    t.truth(find(body, "|level2                                  = 2\n") >= 0);
}
