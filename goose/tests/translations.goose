import std;
import binary;
import os;
import game from "../game";
import testing from "../../tools/vendor/goose-test/testing";

fn inherited_rules<T>(t: T&) {
    var book = game::Descriptions {};
    let count = "description\n1 count\n1\n# \"Count {0}\"\nlang \"French\"\n1\n# \"Quantité {0}\"\n";
    let indexed = book.index_text("root", str(count, "description\n2 a b\n1\n# # \"Both {0}/{1}\""), "English") &&
       book.index_text("same", str("include \"root\"\nno_description a\n no_description count\n", count), "English") &&
       book.index_text("changed", "include \"same\"\ndescription\n1 count\n1\n# \"Count {0}\"\nlang \"French\"\n1\n# \"Nombre {0}\"", "English");
    if !indexed { t.fail("overrides"); }
    var hits: i64[>..] = [];
    book.lookup_groups(1, "count", false, hits);
    if hits.len != 1 || hits[0] != 0 { t.fail("identical localization changed position"); }
    hits.clear();
    book.lookup_groups(2, "count", false, hits);
    if hits.len != 1 || hits[0] != 3 { t.fail("changed localization kept old position"); }
    hits.clear();
    if book.lookup_groups(1, "b", false, hits) || hits.len != 0 || !book.suppresses(1, "a") { t.fail("compound suppression"); }
    book.lookup_groups(0, "b", false, hits);
    if hits.len != 1 { t.fail("modified parent"); }
}

fn compiled_bounds<T>(t: T&) {
    let source = "description\n2 a b\n4\n# # \"first wildcard\"\n#|# # \"later wildcard\"\n!1|2 #|0 \"negated\"\n1|99# 0 \"bounded\"\nlang \"French\"\n4\n# # \"premier\"\n#|# # \"autre\"\n!1|2 #|0 \"négation\"\n1|99# 0 \"borné\"";
    var book = game::Descriptions {};
    if !book.index_text("limits", source, "French") { t.fail("compiled ranges"); }
    fn check(a: i64, b: i64, mask: u64, expected: u8[:]) {
        var low: i64[>..] = []; var high: i64[>..] = [];
        let rule, missing = game::select_rule(book.groups[0], [game::Stat { "a", a, a }, game::Stat { "b", b, b }], false, low, high, mask);
        if rule.template != expected || missing != 0 { t.fail(expected); }
    }
    check(1, 3, 0, "premier");
    check(-9223372036854775808, -1, 0, "négation");
    check(9223372036854775807, 0, 0, "négation");
    check(25, 0, 1, "négation"); // Quality operand is 0.5, not 0 or 25.
    check(50, 0, 1, "borné");
}

fn indexed<T>(t: T&) {
    var book = game::Descriptions {};
    let base = "description\n2 low high\n1\n# # \"Range {0} to {1}\"\ndescription\n1 count\n6\n# \"Fallback {0}\"\n5 \"Exact {0}\"\n5 \"Later exact {0}\"\n# gem_quality \"Quality fallback {0}\"\n7 gem_quality \"Exact quality {0}\"\n7 gem_quality \"Later exact quality {0}\"\ndescription\n1 obsolete\n1\n# \"Old\"";
    let child = "include \"base.csd\"\nno_description obsolete\ndescription\n1 count\n1\n# gem_quality \"New {0}\"";
    if !book.index_text("base.csd", base, "French") || !book.index_text("skill.csd", child, "English") { t.fail("descriptions"); }
    fn check(file: i64, id: u8[:], n: i64, quality: bool, expected: u8[:]) {
        let stat = game::Stat { id, n, n };
        var hits: i64[>..] = [];
        book.match_groups(file, [stat], quality, hits);
        if hits.len != 1 { t.fail("group count"); }
        let group = book.groups[hits[0]];
        var low: i64[>..] = []; var high: i64[>..] = [];
        let rule, missing = game::select_rule(group, [stat], quality, low, high);
        let result, valid = game::render_stat(rule.template, rule.modifiers, low, high);
        if !valid || result != expected || (missing != 0) != (id == "high") { t.fail(str(expected, " got ", result)); }
    }
    check(0, "count", 5, false, "Exact 5");
    check(0, "count", 9, false, "Fallback 9");
    check(0, "count", 5, true, "Quality fallback 5");
    check(0, "count", 7, true, "Exact quality 7");
    check(1, "count", 5, false, "Exact 5");
    check(1, "count", 5, true, "New 5");
    check(1, "high", 7, false, "Range 0 to 7");
    if !book.suppresses(1, "obsolete") || book.suppresses(0, "obsolete") { t.fail("no_description"); }
    var skill = game::Descriptions {};
    let block_text = "no_identifiers\n\ndescription\n1 radius\n2\n# table_only \"Radius@{0}\"\n# \"Radius is {0} metres\"\n";
    if !skill.index_text("active", block_text, "English") { t.fail("skill dictionary"); }
    var small: i64[>..] = []; var large: i64[>..] = [];
    let line, missing = game::select_rule(skill.groups[0], [game::Stat { "radius", 1, 2 }], false, small, large);
    if line.template != "Radius is {0} metres" { t.fail("table-only format leaked into skill"); }
    let inherited = "description\r\n1 action_speed_-%\r\n1\r\n# \"Speed {0}\"\r\n";
    let suppress = "include \"root.csd\"\r\nno_description action_speed_-%\r\nno_description map_summon_exploding_buff_storms\r\ndescription\r\n1 life\r\n1\r\n# \"Life {0}\"\r\n";
    if !book.index_text("root.csd", inherited, "English") || !book.index_text("child.csd", suppress, "English") { t.fail("CRLF"); }
    if !book.suppresses(3, "action_speed_-%") || !book.suppresses(3, "map_summon_exploding_buff_storms") { t.fail("inherited suppression"); }
    var received: i64[>..] = [];
    book.match_groups(3, [game::Stat { "action_speed_-%", 1, 1 }, game::Stat { "life", 2, 2 }], false, received);
    if received.len != 1 || book.groups[received[0]].ids[0] != "life" { t.fail("suppressed group"); }
    check(2, "action_speed_-%", 1, false, "Speed 1");
    check(3, "life", 2, false, "Life 2");
    let compound = "description\n2 a b\n1\n# # \"Both {0}/{1}\"\ndescription\n1 solo\n1\n# \"Single {0}\"\ndescription\n2 b a\n1\n# # \"Reversed {0}/{1}\"";
    if !book.index_text("groups", compound, "English") { t.fail("compound groups"); }
    let input = [game::Stat { "solo", 4, 4 }, game::Stat { "b", 6, 6 }, game::Stat { "a", 8, 8 }, game::Stat { "a", 9, 9 }];
    received.clear(); book.match_groups(4, input, false, received);
    if received.len != 3 { t.fail("duplicate compound"); }
    for hit, i in received {
        if hit != [1, 0, 2][i] + book.groups.len - 3 { t.fail("group order"); }
        var lo: i64[>..] = []; var hi: i64[>..] = [];
        let rule, mask = game::select_rule(book.groups[hit], input, false, lo, hi);
        let text, rendered = game::render_stat(rule.template, rule.modifiers, lo, hi);
        if !rendered || mask != 0 || text != ["Single 4", "Both 9/6", "Reversed 6/9"][i] { t.fail("compound translation"); }
    }
    if !book.index_text("alias", "description\n1 virtual_plague_bearer_maximum_stored_poison_damage\n1\n# \"Damage {0}\"", "English") { t.fail("alias"); }
    check(5, "corrosive_shroud_maximum_stored_poison_damage", 25, false, "Damage 25");
    book.custom = book.files.len;
    if !book.index_text("custom", "description\n1 count\n1\n# \"Custom {0}\"", "English") { t.fail("custom"); }
    check(0, "count", 5, false, "Custom 5");
    if !book.index_text("restored", "no_description count\ndescription\n1 count\n1\n# \"Here {0}\"", "English") { t.fail("replacement"); }
    check(7, "count", 1, false, "Here 1");
    if book.index_text("broken", "description\n1 invalid\n1\n# \"unclosed", "English") { t.fail("invalid description"); }
}

// Deliberately put the decoding boundary inside a long localized rule.
fn chunked_descriptions<T>(t: T&) {
    var text = str("include \"root\"\r\ndescription\r\n1 count\r\n1\r\n# \"Count {0}\"\r\nlang \"French\"\r\n1\r\n# \"Quantité ");
    text.push_n('a', 132000);
    text.append(" 🧊 {0}\"\r\nno_description obsolete\r\ndescription second\n1 speed\n1\n# \"Speed {0}\"\nlang \"French\"\n1\n# \"Vitesse {0}\"");
    var raw: u8[>..] = [255, 254];
    each_utf8(text) { cp =>
        if cp <= 0xffff { binary::write_u16le(raw, cp as u16); }
        else {
            binary::write_u16le(raw, (0xd800 + ((cp - 0x10000) >> 10)) as u16);
            binary::write_u16le(raw, (0xdc00 + (cp & 1023)) as u16);
        }
    };
    for start in [0, 2] {
        var book = game::Descriptions {};
        if !book.index_text("root", text, "French") || !book.index_utf16("child", raw[start..], "French") { t.fail("chunked descriptions"); }
        if book.files.len != 2 || book.files[1].first != 2 || book.files[1].stop != 4 ||
           book.files[1].includes.len != 1 || book.files[1].includes[0] != "root" || !book.suppresses(1, "obsolete") { t.fail("description file boundaries"); }
        for i in 2 {
            if book.groups[i].signature != book.groups[2 + i].signature || book.groups[i].rules[0].template != book.groups[2 + i].rules[0].template {
                t.fail("localized template or signature changed at boundary");
            }
        }
        if book.groups[3].rules[0].template != "Vitesse {0}" { t.fail("lost last group"); }
    }
    for tail in ["x", "\x00\x00", "\x00\xd8", "\x00\xdc", "\x00\xd8x\x00"] {
        var broken = game::Descriptions {};
        if broken.index_utf16("invalid", str(raw, tail), "English") || broken.source("invalid") >= 0 { t.fail("invalid UTF-16 accepted"); }
    }
}

fn test_translation_descriptions(t: Test&) {
    inherited_rules(t);
    compiled_bounds(t);
    indexed(t);
    chunked_descriptions(t);
}

fn test_translation_fixture(t: Test&) {
    let source = embed_file("../../tests/unit/game/formats/fixtures/Metadata/StatDescriptions/descriptions_base.txt");
    let text, ok = game::stat_text(source);
    if !ok { t.fail("UTF-16 CSD"); }
    fn expect(id: u8[:], values: i64[:], expected: u8[:]) {
        let rendered, found = game::translate(text, id, values, "English");
        if !found || rendered != expected { t.fail(str(id, ": ", found, " [", rendered, "]")); }
    }
    expect("test_multiple_values test_multiple_values2", [10, 20], "Multiple: 10 20 10 20");
    expect("tag_size1_uq2_no1", [30], "tag_size1_uq2_v1: 30");
    expect("tag_size1_uq2_no1", [61], "tag_size1_uq2_v2: 61");
    expect("test_not_body test_not", [1, 0], "Not value fails: 1");
    expect("test_plus", [10], "Plus: +10");
    expect("test_empty_value_plus_d", [-1], "-1 emp_value_plus_d");
    expect("test_dollar_d_quantifier_divide_by_one_hundred", [150], "Quantifier /100: 1.5");
    let missing, got = game::translate(text, "test_value_not_in_range", [-1], "English");
    if got { t.fail("out of bounds"); }
    let local, found = game::translate("description\n1 life\n1\n# \"{} Life\"\nlang \"French\"\n1\n# \"{} Vie\"", "life", [15], "French");
    if !found || local != "15 Vie" { t.fail("localized variant"); }
}

fn test_translation_rules(t: Test&) {
    for name, i in ["divide_by_one_hundred", "milliseconds_to_seconds", "per_minute_to_per_second"] {
        let divisor = [100, 1000, 60][i];
        let rules = str("description\n4 a b c d\n1\n# # # # \"{0}/{1}/{2}/{3}\" ", name, "_0dp 1 ", name, "_1dp 2 ", name, "_2dp 3 ", name, "_2dp_if_required 4");
        let result, valid = game::translate(rules, "a b c d", [divisor * 3 / 2, divisor, divisor / 2, divisor / 2], "English");
        if !valid || result != "1/1.0/0.50/0.5" { t.fail(name); }
    }
    fn rate(rule: u8[:], value: i64, expected: u8[:]) {
        let result, valid = game::render_stat("{0}", str(rule, " 1"), [value]);
        if !valid || result != expected { t.fail(str(rule, ": expected ", expected, ", got ", result)); }
    }
    rate("divide_by_three", 10, "3.33333");
    rate("divide_by_ten_1dp", 20, "2.0");
    rate("divide_by_ten_1dp_if_required", 20, "2");
    rate("divide_by_ten_1dp_if_required", -15, "-1.5");
    rate("old_leech_percent", 32, "6.4");
    rate("old_leech_permyriad", 525, "1.05");
    rate("permyriad_per_minute_to_%_per_second", 16200, "2.7");
    rate("negate_and_double", -4, "8");
    rate("degrees_per_second_to_degrees_2dp_if_required", 270, "1.33");
    rate("multiplicative_permyriad_damage_modifier", -50, "99.5");
    rate("locations_to_metres", 25, "2.5");
    let marked, good = game::render_stat("X {0}", "negate_and_double 1 canonical_line canonical_stat 1", [-3]);
    if !good || marked != "X 6" { t.fail("metadata modifiers"); }
    rate("per_minute_to_per_second", 117, "2");
    rate("per_minute_to_per_second", 12087, "201.5");
    rate("per_minute_to_per_second_1dp", 9, "0.2");
    rate("per_minute_to_per_second_1dp", 15, "0.3");
    rate("milliseconds_to_seconds_1dp", 150, "0.2");
    rate("milliseconds_to_seconds_1dp", 1000, "1.0");
    rate("milliseconds_to_seconds_2dp_if_required", 725, "0.73");
    rate("milliseconds_to_seconds_2dp_if_required", -725, "-0.73");
    rate("milliseconds_to_seconds_2dp_if_required", 10000, "10");
    let rounded, range_ok = game::render_stat("{0}", "per_minute_to_per_second_1dp 1", [47], [48]);
    if !range_ok || rounded != "(0.8-0.8)" { t.fail("rounded roll range"); }
    if !game::accepts("1|99#", 10) { t.fail("client bound with trailing wildcard"); }
    let signed, valid = game::render_stat("{0:+d}, again {0}; {1:+d}", "", [4, 0], [8, 0]);
    if !valid || signed != "+(4-8), again (4-8); 0" { t.fail("signed ranges"); }
    let compound, scaled = game::render_stat("Tablets {0}", "negate 1 divide_by_two_0dp 1", [4], [8]);
    if !scaled || compound != "Tablets -(2-4)" { t.fail("compound range"); }
    for standalone in [true, false] {
        let n, valid = game::render_stat("{0}% reduced", "negate 1", [-15], [-10], standalone);
        if !valid || n != "(10-15)% reduced" { t.fail("negative roll"); }
    }
    let progression, ok_progress = game::render_stat("{0}% reduced", "negate 1", [-15], [-10], false, 0, true);
    let paired, good_pair = game::render_stat("{0}% and {1}% reduced", "negate 1 negate 2", [-15, -20], [-10, -5]);
    if !ok_progress || progression != "(15-10)% reduced" || !good_pair || paired != "(15-10)% and (20-5)% reduced" { t.fail("correlated rolls"); }
    for raw, i in [embed_file("../../pypoe/resources/poe1/custom_descriptions.txt"), embed_file("../../pypoe/resources/poe2/custom_descriptions.txt")] {
        var book = game::Descriptions {};
        let body, decoded = game::stat_text(raw, true);
        if !decoded || !book.index_text("custom", body, "English") || book.groups.len != [233, 8][i] { t.fail("custom descriptions"); }
    }
    let labelled, replaced = game::render_stat("Sacrifice {0} for {1} {0}", "", [-11040, 4], [], false, 0, false, [game::StatLabel { 0, "20 Regal Orbs" }]);
    if !replaced || labelled != "Sacrifice 20 Regal Orbs for 4 20 Regal Orbs" { t.fail("label arguments"); }
    let explicit = "description\n2 a b\n3\n!1|3 # \"outside {0:+d} {}\"\n1|3 !#|0 \"inside {1} {0} {}\"\n# # \"fallback\"";
    for pair, i in [[4, 5], [3, 5], [1, -1]] {
        let actual, ok = game::translate(explicit, "a b", pair, "English");
        if !ok || actual != ["outside +4 5", "inside 5 3 5", "fallback"][i] { t.fail("implicit slots"); }
    }
    let wildcard, hit = game::translate("description\n1 damage\n2\n!# \"never\"\n# \"fallback\"", "damage", [5], "English");
    if !hit || wildcard != "fallback" { t.fail("negated wildcard"); }
    let coloured, colour_ok = game::render_stat("<enchanted>{{{0}%% increased Pack size}}\\n{1:+d}", "", [7, 9]);
    if !colour_ok || coloured != "<enchanted>{{7% increased Pack size}}\n+9" { t.fail("colour braces"); }
    if game::accepts("!2|5", 4) || !game::accepts("!2|5", 6) { t.fail("negated interval"); }
}

fn test_external_paths(t: Test&) {
    var list: u8[>..] = [];
    if !env("PYPOE_TRANSLATION_PATHS", list) || list.len == 0 {
        t.skip("external description paths not set in PYPOE_TRANSLATION_PATHS");
    }
    var paths: (const u8[:])[>..] = [];
    for line in split(list, '\n') { if line.len > 0 { paths.push(line); } }
    if paths.len == 0 { t.skip("no external description paths in PYPOE_TRANSLATION_PATHS"); }
    var index = 0;
    for path in paths {
        let label = str("path", index);
        index++;
        t.named(label) {
            var book = game::Descriptions {};
            var data: u8[>..] = [];
            let loaded = read_file(path, data) && book.index_text(path, data, "English");
            if !loaded { t.fail(str(path, " ", book.groups.len, " ", book.error, ": cannot index descriptions")); }
            t.truth(loaded);
        };
    }
}

fn test_locale_independent_numbers(t: Test&) {
    fn formatted(rule: u8[:], input: f64, expected: u8[:]) {
        var number = game::StatNumber { input };
        t.truth(game::scale_stat(number, rule));
        var text: u8[>..] = [];
        game::stat_number(text, number, number.value);
        t.equal(text, expected, rule);
    }
    formatted("divide_by_three", 3703701.0, "1234567");
    formatted("divide_by_three", 10.0, "3.33333");
    formatted("divide_by_two_0dp", 5.2, "2");
}
