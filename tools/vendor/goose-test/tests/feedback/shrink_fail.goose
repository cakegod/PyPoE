import testing from "../../testing";
// M15: counterexamples include the deterministic seed and a minimal failing case.
fn test_int_range(t: Test&) { t.check_int_range(8, 0, 20) { n => n % 2 == 0 }; }
fn test_int_pair(t: Test&) { t.check_int_pair(64, 0, 10, 0, 10) { a, b => !(a % 3 == 2 && b % 4 == 1) }; }
fn test_bytes(t: Test&) { t.check_bytes("abcd!xyz") { s => find(s, "!") < 0 }; }
fn shrink_by_one(n: i64) -> i64, bool { if n <= 0 { return 0, false; } return n - 1, true; }
fn test_custom_shrink(t: Test&) { t.check_shrink(9, 20, shrink_by_one) { n => n != 9 && n != 4 }; }
