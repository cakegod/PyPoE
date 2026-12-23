import testing from "../../testing";
fn root(ctx: Test&) { let _ = ctx.sandbox(); }
fn test_bad(t: Test&) { root(t); }
