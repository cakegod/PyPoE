import testing from "../../testing";
fn test_mixed(t: Test&) {
    t.named("1") { t.truth(true); };
    t.cases(1) { i => t.equal(i, 0); };
    t.named_id("1a", "same") { t.truth(true); };
    t.named("same") { t.truth(true); };
    t.named("same") { t.truth(true); };
}
