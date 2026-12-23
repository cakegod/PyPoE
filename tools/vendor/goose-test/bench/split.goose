import testing from "../testing";
import process from "../process";
// m5 benchmark: the same four jobs split into test functions can run in parallel.
fn one(t: Test&) { let _, _ = t.expect(["/bin/sleep", "0.25"], ProcessOptions {}); }
fn test_a(t: Test&) { one(t); }
fn test_b(t: Test&) { one(t); }
fn test_c(t: Test&) { one(t); }
fn test_d(t: Test&) { one(t); }
