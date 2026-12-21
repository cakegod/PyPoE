import std;
import game from "../game";
fn main() {
    let source = embed_file("../../tests/unit/game/formats/fixtures/Metadata/StatDescriptions/descriptions_base.txt");
    let text, ok = game::stat_text(source);
    if !ok { abort("UTF-16 CSD"); }
    fn expect(id: u8[:], values: i64[:], expected: u8[:]) {
        let rendered, found = game::translate(text, id, values, "English");
        if !found || rendered != expected { print(id, ": ", found, " [", rendered, "]"); abort(id); }
    }
    expect("test_multiple_values test_multiple_values2", [10, 20], "Multiple: 10 20 10 20");
    expect("tag_size1_uq2_no1", [30], "tag_size1_uq2_v1: 30");
    expect("tag_size1_uq2_no1", [61], "tag_size1_uq2_v2: 61");
    expect("test_not_body test_not", [1, 0], "Not value fails: 1");
    expect("test_plus", [10], "Plus: +10");
    expect("test_empty_value_plus_d", [-1], "-1 emp_value_plus_d");
    expect("test_dollar_d_quantifier_divide_by_one_hundred", [150], "Quantifier /100: 1.5");
    let missing, got = game::translate(text, "test_value_not_in_range", [-1], "English");
    if got { abort("out of bounds"); }
    let local, found = game::translate("description\n1 life\n1\n# \"{} Life\"\nlang \"French\"\n1\n# \"{} Vie\"", "life", [15], "French");
    if !found || local != "15 Vie" { abort("localized variant"); }
    for name, i in ["divide_by_one_hundred", "milliseconds_to_seconds", "per_minute_to_per_second"] {
        let divisor = [100, 1000, 60][i];
        let rules = str("description\n4 a b c d\n1\n# # # # \"{0}/{1}/{2}/{3}\" ", name, "_0dp 1 ", name, "_1dp 2 ", name, "_2dp 3 ", name, "_2dp_if_required 4");
        let result, valid = game::translate(rules, "a b c d", [divisor * 3 / 2, divisor, divisor / 2, divisor / 2], "English");
        if !valid || result != "1/1.0/0.50/0.5" { abort(name); }
    }
    fn rate(rule: u8[:], value: i64, expected: u8[:]) {
        let result, valid = game::render_stat("{0}", str(rule, " 1"), [value]);
        if !valid || result != expected { print(rule, ": ", result); abort(expected); }
    }
    rate("per_minute_to_per_second", 117, "2");
    rate("per_minute_to_per_second", 12087, "201.5");
    rate("per_minute_to_per_second_1dp", 9, "0.2");
    rate("per_minute_to_per_second_1dp", 15, "0.3");
    rate("milliseconds_to_seconds_1dp", 150, "0.2");
    rate("milliseconds_to_seconds_1dp", 1000, "1.0");
    rate("milliseconds_to_seconds_2dp_if_required", 725, "0.73");
    rate("milliseconds_to_seconds_2dp_if_required", -725, "-0.73");
    rate("milliseconds_to_seconds_2dp_if_required", 10000, "10");
    let signed, valid = game::render_stat("{0:+d}, again {0}; {1:+d}", "", [4, 0], [8, 0]);
    if !valid || signed != "+(4-8), again (4-8); 0" { abort("signed ranges"); }
    let compound, scaled = game::render_stat("Tablets {0}", "negate 1 divide_by_two_0dp 1", [4], [8]);
    if !scaled || compound != "Tablets -(2-4)" { abort("compound range"); }
    if game::accepts("!2|5", 4) || !game::accepts("!2|5", 6) { abort("negated interval"); }
}
