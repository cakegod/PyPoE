import testing from "../../testing";
// M15: deterministic property, generator, boundary, pair, string, byte and custom shrink helpers.
fn shrink_toward_zero(n: i64) -> i64, bool {
    if n <= 0 { return 0, false; }
    return n - 1, true;
}
fn test_properties(t: Test&) {
    t.property(5) { r => let n = rand_u64(r); t.equal(n, n); };
    t.property_pair(5, 0, 10, 0, 10) { a, b => t.truth(a >= 0 && a <= 10 && b >= 0 && b <= 10); };
    t.property_bytes(4, "ab\n", 3) { s => t.truth(s.len <= 3); };
    t.check_int_boundaries(-2, 3) { n => n >= -2 && n <= 3 };
    t.check_int_range(5, 0, 20) { n => n >= 0 && n <= 20 };
    t.check_int_pair(5, 0, 5, 0, 5) { a, b => a >= 0 && b >= 0 };
    t.check_shrink(5, 10, shrink_toward_zero) { n => n >= 0 };
    t.check_string("abc") { s => s.len >= 0 };
    t.check_bytes("abc") { s => s.len >= 0 };
}
