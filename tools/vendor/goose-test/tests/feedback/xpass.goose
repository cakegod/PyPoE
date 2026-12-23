import testing from "../../testing";
fn test_xpass(t: Test&) { t.xfail("should fail") { t.equal("2", "2"); }; }
