import std;
import binary;
import os;
import game from "../game";
import testing;
import .translations_helpers;

fn translation_descriptions(t: Test&) {
    inherited_rules(t);
    compiled_bounds(t);
    indexed(t);
    chunked_descriptions(t);
}

fn translation_fixture(t: Test&) {
    let source = embed_file("../../tests/unit/game/formats/fixtures/Metadata/StatDescriptions/descriptions_base.txt");
    let text, ok = game::stat_text(source);
    if !ok { t.check(false, "UTF-16 CSD"); }
    fn expect(id: u8[:], values: i64[:], expected: u8[:]) {
        let rendered, found = game::translate(text, id, values, "English");
        if !found || rendered != expected { t.check(false, str(id, ": ", found, " [", rendered, "]")); }
    }
    expect("test_multiple_values test_multiple_values2", [10, 20], "Multiple: 10 20 10 20");
    expect("tag_size1_uq2_no1", [30], "tag_size1_uq2_v1: 30");
    expect("tag_size1_uq2_no1", [61], "tag_size1_uq2_v2: 61");
    expect("test_not_body test_not", [1, 0], "Not value fails: 1");
    expect("test_plus", [10], "Plus: +10");
    expect("test_empty_value_plus_d", [-1], "-1 emp_value_plus_d");
    expect("test_dollar_d_quantifier_divide_by_one_hundred", [150], "Quantifier /100: 1.5");
    let missing, got = game::translate(text, "test_value_not_in_range", [-1], "English");
    if got { t.check(false, "out of bounds"); }
    let local, found = game::translate("description\n1 life\n1\n# \"{} Life\"\nlang \"French\"\n1\n# \"{} Vie\"", "life", [15], "French");
    if !found || local != "15 Vie" { t.check(false, "localized variant"); }
}

fn translation_rules(t: Test&) {
    for name, i in ["divide_by_one_hundred", "milliseconds_to_seconds", "per_minute_to_per_second"] {
        let divisor = [100, 1000, 60][i];
        let rules = str("description\n4 a b c d\n1\n# # # # \"{0}/{1}/{2}/{3}\" ", name, "_0dp 1 ", name, "_1dp 2 ", name, "_2dp 3 ", name, "_2dp_if_required 4");
        let result, valid = game::translate(rules, "a b c d", [divisor * 3 / 2, divisor, divisor / 2, divisor / 2], "English");
        if !valid || result != "1/1.0/0.50/0.5" { t.check(false, name); }
    }
    fn rate(rule: u8[:], value: i64, expected: u8[:]) {
        let result, valid = game::render_stat("{0}", str(rule, " 1"), [value]);
        if !valid || result != expected { t.check(false, str(rule, ": expected ", expected, ", got ", result)); }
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
    if !good || marked != "X 6" { t.check(false, "metadata modifiers"); }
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
    if !range_ok || rounded != "(0.8-0.8)" { t.check(false, "rounded roll range"); }
    if !game::accepts("1|99#", 10) { t.check(false, "client bound with trailing wildcard"); }
    let signed, valid = game::render_stat("{0:+d}, again {0}; {1:+d}", "", [4, 0], [8, 0]);
    if !valid || signed != "+(4-8), again (4-8); 0" { t.check(false, "signed ranges"); }
    let compound, scaled = game::render_stat("Tablets {0}", "negate 1 divide_by_two_0dp 1", [4], [8]);
    if !scaled || compound != "Tablets -(2-4)" { t.check(false, "compound range"); }
    for standalone in [true, false] {
        let n, valid = game::render_stat("{0}% reduced", "negate 1", [-15], [-10], standalone);
        if !valid || n != "(10-15)% reduced" { t.check(false, "negative roll"); }
    }
    let progression, ok_progress = game::render_stat("{0}% reduced", "negate 1", [-15], [-10], false, 0, true);
    let paired, good_pair = game::render_stat("{0}% and {1}% reduced", "negate 1 negate 2", [-15, -20], [-10, -5]);
    if !ok_progress || progression != "(15-10)% reduced" || !good_pair || paired != "(15-10)% and (20-5)% reduced" { t.check(false, "correlated rolls"); }
    for raw, i in [embed_file("../../pypoe/resources/poe1/custom_descriptions.txt"), embed_file("../../pypoe/resources/poe2/custom_descriptions.txt")] {
        var book = game::Descriptions {};
        let body, decoded = game::stat_text(raw, true);
        if !decoded || !book.index_text("custom", body, "English") || book.groups.len != [233, 8][i] { t.check(false, "custom descriptions"); }
    }
    let labelled, replaced = game::render_stat("Sacrifice {0} for {1} {0}", "", [-11040, 4], [], false, 0, false, [game::StatLabel { 0, "20 Regal Orbs" }]);
    if !replaced || labelled != "Sacrifice 20 Regal Orbs for 4 20 Regal Orbs" { t.check(false, "label arguments"); }
    let explicit = "description\n2 a b\n3\n!1|3 # \"outside {0:+d} {}\"\n1|3 !#|0 \"inside {1} {0} {}\"\n# # \"fallback\"";
    for pair, i in [[4, 5], [3, 5], [1, -1]] {
        let actual, ok = game::translate(explicit, "a b", pair, "English");
        if !ok || actual != ["outside +4 5", "inside 5 3 5", "fallback"][i] { t.check(false, "implicit slots"); }
    }
    let wildcard, hit = game::translate("description\n1 damage\n2\n!# \"never\"\n# \"fallback\"", "damage", [5], "English");
    if !hit || wildcard != "fallback" { t.check(false, "negated wildcard"); }
    let coloured, colour_ok = game::render_stat("<enchanted>{{{0}%% increased Pack size}}\\n{1:+d}", "", [7, 9]);
    if !colour_ok || coloured != "<enchanted>{{7% increased Pack size}}\n+9" { t.check(false, "colour braces"); }
    if game::accepts("!2|5", 4) || !game::accepts("!2|5", 6) { t.check(false, "negated interval"); }
}

fn external_paths(t: Test&) {
    var list: u8[>..] = [];
    if !env("PYPOE_TRANSLATION_PATHS", list) || list.len == 0 {
        t.omit(Omit.Skip, "external description paths not set in PYPOE_TRANSLATION_PATHS");
    }
    var paths: (const u8[:])[>..] = [];
    for line in split(list, '\n') { if line.len > 0 { paths.push(line); } }
    if paths.len == 0 { t.omit(Omit.Skip, "no external description paths in PYPOE_TRANSLATION_PATHS"); }
    var index = 0;
    for path in paths {
        let label = str("path", index);
        index++;
        t.it(label) {
            var book = game::Descriptions {};
            var data: u8[>..] = [];
            let loaded = read_file(path, data) && book.index_text(path, data, "English");
            if !loaded { t.check(false, str(path, " ", book.groups.len, " ", book.error, ": cannot index descriptions")); }
            t.check(loaded);
        };
    }
}

fn locale_independent_numbers(t: Test&) {
    fn formatted(rule: u8[:], input: f64, expected: u8[:]) {
        var number = game::StatNumber { input };
        t.check(game::scale_stat(number, rule));
        var text: u8[>..] = [];
        game::stat_number(text, number, number.value);
        t.equal(text, expected, rule);
    }
    formatted("divide_by_three", 3703701.0, "1234567");
    formatted("divide_by_three", 10.0, "3.33333");
    formatted("divide_by_two_0dp", 5.2, "2");
}
