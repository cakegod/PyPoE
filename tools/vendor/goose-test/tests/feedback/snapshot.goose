import testing from "../../testing";
// m2: snapshot approval only writes with --approve and reports the diff.
fn test_snapshot(t: Test&) {
    let dir = t.make_fixture_dir(t.repo_root(), ".cache/goose/feedback-snapshot");
    let path = str(dir, "/snapshot.txt");
    var value: u8[>..] = [];
    let actual: u8[>..] = if env("GT_SNAPSHOT_VALUE", value) { str(value) } else { "new value\n" };
    t.snapshot(actual, path, "snapshot review");
}
