import testing from "../../testing";
// M9: separate function, row/iteration, assertion and outcome counters.
fn test_rows(t: Test&) { t.cases(3) { i => t.truth(true); }; }
fn test_plain(t: Test&) { t.equal(1, 1); }
