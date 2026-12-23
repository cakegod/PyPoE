import testing from "../../testing";
// M1: suite argv after -- reach t.raw_args()/first_raw_arg().
fn test_suite_args(t: Test&) {
    let rest = t.raw_args();
    t.equal(rest.len, 2);
    t.equal(rest[0], "alpha");
    t.equal(rest[1], "beta gamma");
    t.equal(t.first_raw_arg(), "alpha");
}
