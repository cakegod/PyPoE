import testing from "../../testing";
fn helper<T>(t: T&) { t.truth(true); }
fn test_ok(t: Test&) { helper(t); }
