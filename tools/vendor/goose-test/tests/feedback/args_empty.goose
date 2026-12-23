import testing from "../../testing";
// M1: no suite arguments leaks no runner fields.
fn test_no_suite_args(t: Test&) {
    let rest = t.raw_args();
    t.equal(rest.len, 0);
    t.equal(t.first_raw_arg(), "");
}
