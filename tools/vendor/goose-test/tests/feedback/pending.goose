import testing from "../../testing";
// m7: pending/xfail are separate outcomes, never counted as passed.
fn test_pending(t: Test&) { t.pending("not ready"); }
fn test_xfail(t: Test&) { t.xfail("known bug") { t.equal("3", "2"); }; }
