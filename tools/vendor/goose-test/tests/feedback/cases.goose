import testing from "../../testing";
// m1: two t.cases tables in one test; row IDs use global case numbers, while
// the callback argument is the local table offset.
fn test_two_tables(t: Test&) {
    t.cases(2) { i => t.equal(i, 0); };
    t.cases(2) { i => t.equal(i, 0); };
}
