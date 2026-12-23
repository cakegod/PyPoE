import testing from "../testing";
import process from "../process";
import std;
fn test_checks(t: Test&) {
    t.expect_assertions(10);
    t.not_equal("one", "two"); t.empty(""); t.nonempty("hello");
    t.starts_with("hello", "hel"); t.ends_with("hello", "lo");
    t.approx(0.1 + 0.2, 0.3, 1e-8);
    t.bytes_equal("\xff", "\xff");
    t.json_equal("\"abc\"", "\"a\\u0062c\"");
    t.json_equal("{\"x\":[1,null],\"ok\":true}", "{\"ok\":true,\"x\":[1,null]}");
    t.truth(true);
}
fn test_fixtures(t: Test&) {
    let dir = t.sandbox();
    let path = t.fixture(dir, "in/bytes", "before");
    t.exists(path); t.absent(str(dir, "/missing"));
    t.reject(["/bin/sh", "-c", "echo 'bad input' >&2; exit 7"], "bad input", 7, ProcessOptions { cwd: dir });
    t.unchanged(path, "before");
    t.file_equal(path, "before");
}
fn test_table(t: Test&) {
    t.expect_cases(3);
    t.each_case([2, 4, 6]) { x => t.equal(x % 2, 0); };
}
fn test_sandbox(t: Test&) {
    t.in_sandbox() { dir =>
        dir.put_fixture("file", "original");
        t.preserve(str(dir.root, "/file")) {
            let result = dir.invoke_in(["/bin/cat", "file"]);
            t.equal(result.code, 0); t.empty(result.stderr); t.equal(result.stdout, "original");
        };
    };
}
fn test_command_only(t: Test&) { let _, _ = t.expect(["/bin/true"], ProcessOptions {}); }
fn test_links(t: Test&) {
    t.in_sandbox() { dir =>
        dir.put_fixture("a", "old"); dir.hardlink("a", "b"); dir.symlink("a", "c");
        dir.put_fixture("a", "new");
        t.file_equal(str(dir.root, "/b"), "old"); t.file_equal(str(dir.root, "/c"), "new");
        dir.expect_files(["a", "b", "c"]);
    };
}
