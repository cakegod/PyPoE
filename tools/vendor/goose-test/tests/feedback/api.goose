import testing from "../../testing";
import process from "../../process";
import dictionary;
fn fixtures<T>(t: T&) {
    let root = t.sandbox();
    let path = t.fixture(root, "value", "data");
    t.dir_exists(root);
    t.file_exists(path);
    let out, err = t.expect(["/bin/true"]);
    t.empty(out);
    let value, _ = t.expect(["/bin/echo", "ok"], ProcessOptions {}, 0, "echo");
    t.equal(value, "ok\n");
}
fn test_helpers(t: Test&) { fixtures(t); }
fn test_optional(t: Test&) {
    var values: dictionary<i64, i64> = dictionary<i64, i64> {};
    values.insert(1, 0);
    t.is_some(values.get(1));
    t.is_none(values.get(2));
    let value = t.require_some(values.get(1));
    t.equal(value, 0);
}
fn test_collections(t: Test&) {
    t.is_false(false);
    t.sorted([1, 2, 2]);
    t.unique([1, 2, 3]);
    t.same_multiset([1, 2, 1], [1, 1, 2]);
}
