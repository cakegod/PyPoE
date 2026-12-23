import testing from "../../testing";
// M4, m3: typed assertions and same_file name values, paths and reason.
fn test_contains_item(t: Test&) { t.contains_item([1, 2], 3, "item reason"); }
fn test_same_items(t: Test&) { t.same_items([1, 2], [1, 3], "items reason"); }
fn test_less(t: Test&) { t.less(3, 2, "less reason"); }
fn test_same_file(t: Test&) {
    let dir = t.sandbox();
    t.write_fixture(dir, "a", "x");
    t.write_fixture(dir, "b", "y");
    t.same_file(str(dir, "/a"), str(dir, "/b"), "identity reason");
}
