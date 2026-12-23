import testing from "../../testing";
extern fn gt_missing_symbol_for_link_check() -> i32;
// M11: frontend compile succeeds but native linking must fail explicitly.
fn test_link(t: Test&) {
    let value = gt_missing_symbol_for_link_check();
    t.equal(value, 0);
}
