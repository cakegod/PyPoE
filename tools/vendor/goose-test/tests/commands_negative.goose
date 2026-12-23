import testing from "../testing";
import process from "../process";
fn test_path(t: Test&) { t.write_fixture(t.temp_dir(), "../escape", "not allowed"); }
fn test_limit(t: Test&) { let _, _ = t.expect(["yes"], ProcessOptions { limit: 1024 }); }
fn test_timeout(t: Test&) { let _, _ = t.expect(["sleep", "1"], ProcessOptions { timeout_ms: 30 }); }
fn test_symlink(t: Test&) {
    let root = t.sandbox();
    let _, _ = t.expect(["/bin/ln", "-s", "..", "parent"], ProcessOptions { cwd: root });
    t.write_fixture(root, "parent/escape", "not allowed");
}
fn test_extra(t: Test&) {
    t.in_sandbox() { dir => dir.put_fixture("extra", "data"); dir.expect_files([]); };
}
