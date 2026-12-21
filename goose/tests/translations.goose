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
}
