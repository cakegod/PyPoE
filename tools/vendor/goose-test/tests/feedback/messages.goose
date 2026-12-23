import testing from "../../testing";
// M3: every assertion names test, file, line, expected, actual and reason.
fn test_truth(t: Test&) { t.truth(false, "reason one"); }
fn test_prefix(t: Test&) { t.starts_with("item", "gem", "prefix reason"); }
fn test_row(t: Test&) { t.named("has space") { t.equal(1, 2, "eq reason"); }; }
fn test_approx(t: Test&) { t.approx(1.0, 2.0, 0.1, "tol reason"); }
fn test_contains(t: Test&) { t.contains("abc", "zz", "needle reason"); }
