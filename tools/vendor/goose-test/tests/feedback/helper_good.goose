import testing from "../../testing";
fn helper<T>(t: T&) { t.truth(true); }
fn test_ok(t: Test&) { helper(t); }
struct Other {}
fn truth(x: Other&) {}
fn unrelated(t: Test&, x: Other&) { x.truth(); }
