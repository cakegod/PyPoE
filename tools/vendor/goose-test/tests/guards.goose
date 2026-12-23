import testing from "../testing";
import process from "../process";
fn test_return(t: Test&) { t.expect_cases(3); t.cases(3) { i => t.truth(true); if i == 1 { return; } }; }
fn test_property(t: Test&) { t.generated(3) { i => t.truth(i != 1); }; }
fn test_precision(t: Test&) { t.json_equal("9223372036854775808", "9223372036854775809"); }
fn test_signal(t: Test&) { let _, _ = t.expect(["/bin/sh", "-c", "kill -TERM $$"], ProcessOptions {}, 143); }
