import testing from "../testing";
import std;
fn test_matrix(t: Test&) {
    for label in ["first", "middle", "last"] {
        t.named(label) { t.equal(label, "middle"); };
    }
}
fn test_indices(t: Test&) {
    t.cases(3) { i => t.equal(i, 1); };
}
