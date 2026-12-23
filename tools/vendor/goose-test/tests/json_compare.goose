import testing from "../testing";
fn test_reordered(t: Test&) {
    t.json_equal("{\"a\":[1,2],\"b\":{\"c\":true}}", "{\"b\":{\"c\":true},\"a\":[1,2]}");
}
fn test_escaped(t: Test&) {
    t.json_equal("\"abc\"", "\"a\\u0062c\"");
    t.json_equal("{\"a\\u0062c\":1}", "{\"abc\":1}");
}
fn test_large_equal(t: Test&) {
    t.json_equal("9223372036854775808", "9223372036854775808");
    t.json_equal("[-0,1.25,1e0]", "[-0, 1.25, 1e0]");
}
fn test_large_diff(t: Test&) { t.json_equal("9223372036854775808", "9223372036854775809"); }
fn test_adjacent(t: Test&) { t.json_equal("[1.0000000000000001]", "[1.0000000000000002]"); }
fn test_int_float(t: Test&) { t.json_equal("1", "1.0"); }
fn test_float_exp(t: Test&) { t.json_equal("1.0", "1e0"); }
fn test_negative_zero(t: Test&) { t.json_equal("-0", "0"); }
fn test_string_number(t: Test&) { t.json_equal("\"1\"", "1"); }
fn test_invalid(t: Test&) { t.json_equal("{", "{}"); }
fn test_duplicate(t: Test&) { t.json_equal("{\"x\":1,\"x\":1}", "{\"x\":1,\"x\":1}"); }
fn test_invalid_number(t: Test&) { t.json_equal("01", "01"); }
fn test_numeric_key(t: Test&) { t.json_equal("{ 1 : 2}", "{ 1 : 2}"); }
fn test_exponent_case(t: Test&) { t.json_equal("1e+2", "1E2"); }
