import testing from "../../testing";
fn test_pass(t: Test&) { t.truth(true); }
fn test_pending(t: Test&) { t.pending("function"); }
fn test_expected(t: Test&) { t.xfail("known") { t.truth(false); }; }
fn test_rows(t: Test&) {
    t.named("pending") { t.pending("named"); };
    t.cases(1) { i => t.pending("numeric"); };
}
fn test_generated(t: Test&) { t.generated(1) { i => t.pending("generated"); }; }
