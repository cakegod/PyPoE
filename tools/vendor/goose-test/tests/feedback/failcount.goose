import testing from "../../testing";
// M2: t.fail records one assertion and --strict accepts a fail-only test.
fn test_fail_only(t: Test&) {
    t.expect_assertions(1);
    t.fail("explicit failure");
}
