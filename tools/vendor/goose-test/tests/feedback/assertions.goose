import testing from "../../testing";
import process from "../../process";
// M4, M5, m3: typed collection/range/identity assertions and reusable
// fixture/directory helpers in testing (no process import required for files).
fn test_collections(t: Test&) {
    t.contains_item([1, 2, 3], 2, "contains item");
    t.excludes_item([1, 2, 3], 4, "excludes item");
    t.same_items([1, 2], [1, 2], "same items");
    t.same_set([1, 2], [2, 1], "same set");
    t.less(1, 2, "less");
    t.greater(3, 2, "greater");
    t.in_range(5, 0, 10, "in range");
    t.equal("a", "a", "equal reason");
    t.not_equal("a", "b", "not equal reason");
    t.bytes_equal("a", "a", "bytes reason");
    t.approx(1.0, 1.0, 0.1, "approx reason");
    t.truth(true, "truth reason");
}
fn test_files_and_links(t: Test&) {
    let dir = t.sandbox();
    t.write_fixture(dir, "a/b.txt", "data");
    t.make_fixture_dir(dir, "empty/sub");
    let link = t.symlink_path(str(dir, "/a/b.txt"), str(dir, "/alias"));
    let hard = t.hardlink_path(str(dir, "/a/b.txt"), str(dir, "/hard"));
    t.same_file(str(dir, "/a/b.txt"), link);
    t.same_file(link, hard, "hardlink identity");
    t.expect_entries(dir, ["a", "alias", "empty", "hard"]);
    t.equal(t.entry_names(dir).len > 0, true);
    t.file_equal(t.fixture(dir, "x.txt", "abc"), "abc");
}
