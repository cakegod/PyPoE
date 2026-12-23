import testing from "../../../testing";
fn same_json(a: i64, b: i64) -> bool { return a == b; }
fn check_helper() -> bool { return same_json(1, 1); }
struct Command { code: i64 }
fn put() -> i64 { return 7; }
