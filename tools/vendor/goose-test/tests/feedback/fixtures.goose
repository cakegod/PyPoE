import testing from "../../testing";
// M5, M13: temp_dir/sandbox lifetime, empty directories, copy/read/embed
// fixtures, suite-relative paths and repo root helpers.
fn test_fixture_helpers(t: Test&) {
    let d1 = t.temp_dir();
    let d2 = t.temp_dir();
    t.equal(d1, d2);
    let s1 = t.sandbox();
    let s2 = t.sandbox();
    t.not_equal(s1, s2, "fresh sandbox per call");
    let empty = t.make_fixture_dir(s1, "empty/sub");
    t.exists(empty);
    t.expect_entries(s1, ["empty"]);
    let path = t.fixture(s2, "x/y.txt", "hello");
    t.file_equal(path, "hello");
    let copied = t.copy_fixture("data.txt", s2, "copied.txt");
    t.file_equal(copied, "fixture-data\n");
    t.equal(t.read_fixture("data.txt"), "fixture-data\n");
    t.equal(t.embed_fixture("data.txt"), "fixture-data\n");
    t.contains(t.fixture_path("fixtures.goose"), "tests/feedback/fixtures.goose");
    t.contains(t.suite_root(), "tests/feedback");
    t.truth(t.repo_root().len > 0);
    t.exists(t.repo_path("Makefile"));
    t.contains(t.entry_names(s2), "copied.txt");
}
