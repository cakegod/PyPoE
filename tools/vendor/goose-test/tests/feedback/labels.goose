import testing from "../../testing";
// M8, m1: display labels with spaces, auto-suffixed duplicates, multiple
// cases tables and row listing/selection.
fn test_labels(t: Test&) {
    t.named("Ice Nova") { t.truth(true); };
    t.named("dup") { t.truth(true); };
    t.named("dup") { t.truth(true); };
    t.cases(2) { i => t.equal(i, i); };
    t.cases(2) { i => t.in_range(i, 0, 1); };
}
