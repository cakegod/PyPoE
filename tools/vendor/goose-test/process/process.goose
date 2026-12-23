import std;
import os;
import testing from "../testing";
extern fn gt_spawn(argv: const u8[:], directory: const u8[:], input: const u8[:], environment: const u8[:], output: u8[:], errors: u8[:], sizes: i64[:], timeout: i64) -> i32;

fn temp_dir(t) -> u8[>..] {
    var root: u8[>..] = [];
    if !env("GOOSE_TEST_TMP", root) { t.fail("missing scratch directory"); }
    let name = str(root, "/case-", t.id);
    if !make_dir(name) { t.fail(name); }
    return name;
}
fn packed_strings(t, strings: const (const u8[:])[:]) -> u8[>..] {
    var result: u8[>..] = [];
    for value in strings {
        if find(value, "\0") >= 0 { t.fail("NUL in argument"); }
        result.append(value); result.push(0);
    }
    return result;
}
// Low-level compatibility boundary: signals use legacy 128+signal encoding.
// Returns status, stdout, stderr. -2 means timeout, -3 output limit.
fn command(t, argv: const (const u8[:])[:], input: u8[:] = "", cwd: u8[:] = "", timeout_ms: i64 = 10000, limit: i64 = 65536, environment: const (const u8[:])[:] = []) -> i64, u8[>..], u8[>..] {
    let status, out, err = t.capture(argv, input, cwd, timeout_ms, limit, environment);
    return if status < -128 { -status } else { status }, out, err;
}
// Distinguishes signaled status (-128-signal) from normal exit and -2/-3 errors.
fn capture(t, argv: const (const u8[:])[:], input: u8[:] = "", cwd: u8[:] = "", timeout_ms: i64 = 10000, limit: i64 = 65536, environment: const (const u8[:])[:] = []) -> i64, u8[>..], u8[>..] {
    if argv.len == 0 || argv[0].len == 0 || timeout_ms < 1 || timeout_ms > 86400000 || limit < 1 || find(cwd, "\0") >= 0 { t.fail("invalid command arguments"); }
    var out: u8[>..] = []; var err: u8[>..] = [];
    out.resize(limit, 0); err.resize(limit, 0);
    var sizes = [0, 0];
    let status = gt_spawn(packed_strings(t, argv), str(cwd, "\0"), input, packed_strings(t, environment), out, err, sizes, timeout_ms);
    if status == -4 { exit(124); }
    if status == -1 { t.fail(str("cannot start or capture ", argv[0])); }
    return status as i64, str(out[..sizes[0]]), str(err[..sizes[1]]);
}
// Named arguments for integration tests. Keep the low-level command function
// for callers that inspect signals, deadlines or output truncation directly.
struct ProcessOptions {
    input:       const u8[:]            = "",
    cwd:         const u8[:]            = "",
    timeout_ms:  i64                    = 10000,
    limit:       i64                    = 65536,
    environment: const (const u8[:])[:] = [],
}
fn run(t, argv: const (const u8[:])[:], opts: ProcessOptions) -> i64, u8[>..], u8[>..] {
    return t.capture(argv, opts.input, opts.cwd, opts.timeout_ms, opts.limit, opts.environment);
}
fn expect(t, argv: const (const u8[:])[:], opts: ProcessOptions, expected: i64 = 0, file: u8[:] = src_file(), line: i64 = src_line()) -> u8[>..], u8[>..] {
    record(t);
    let status, out, err = t.capture(argv, opts.input, opts.cwd, opts.timeout_ms, opts.limit, opts.environment);
    if status < -128 { t.fail(str(argv[0], ": terminated by signal ", -128 - status), file, line); }
    if status == -2 { t.fail(str(argv[0], ": timed out after ", opts.timeout_ms, " ms"), file, line); }
    if status == -3 { t.fail(str(argv[0], ": output exceeded ", opts.limit, " bytes per stream"), file, line); }
    if status != expected { t.fail(str(argv[0], ": expected exit ", expected, ", got ", status, ": ", err), file, line); }
    return out, err;
}
fn sandbox(t) -> u8[>..] {
    let path = str(t.temp_dir(), "/", t.sandbox_id);
    t.sandbox_id++;
    if is_dir(path) || !make_dir(path) { t.fail(str("cannot create fresh sandbox: ", path)); }
    return path;
}
extern fn gt_fixture(root: const u8[:], relative: const u8[:], data: const u8[:]) -> i32;
fn write_fixture(t, root: u8[:], relative: u8[:], data: u8[:]) {
    if find(relative, "\0") >= 0 { t.fail("NUL in fixture path"); }
    for component in split(relative, '/') {
        if component.len == 0 || component == "." || component == ".." { t.fail(str("expected a relative fixture path: ", relative)); }
    }
    if find(root, "\0") >= 0 || gt_fixture(str(root, "\0"), str(relative, "\0"), data) != 0 { t.fail(str("cannot write fixture: ", relative)); }
}
fn fixture(t, root: u8[:], relative: u8[:], data: u8[:]) -> u8[>..] {
    t.write_fixture(root, relative, data); return str(root, "/", relative);
}
fn reject(t, argv: const (const u8[:])[:], hint: u8[:], code: i64 = 1, opts: ProcessOptions = ProcessOptions {}, file: u8[:] = src_file(), line: i64 = src_line()) {
    if code < 1 || code > 255 || hint.len == 0 { t.fail("expected nonzero status and diagnostic", file, line); }
    let out, err = t.expect(argv, opts, code, file, line);
    t.empty(out, file, line); t.contains(err, hint, file, line);
}
// Scope a directory to one block without holding an owning reference in Test.
struct Sandbox { test: Test&, root: const u8[:] }
fn in_sandbox<Body>(t) {
    let root = t.sandbox();
    var dir = Sandbox { t, root };
    Body(dir);
}
fn put_fixture(dir, path: u8[:], data: u8[:]) { dir.test.write_fixture(dir.root, path, data); }
struct Captured { code: i64, stdout: u8[], stderr: u8[] }
fn invoke_in(dir, argv: const (const u8[:])[:], opts: ProcessOptions = ProcessOptions {}) -> Captured {
    if opts.cwd.len > 0 { dir.test.fail("sandbox already sets cwd"); }
    let code, out, err = dir.test.command(argv, opts.input, dir.root, opts.timeout_ms, opts.limit, opts.environment);
    return Captured { code, out, err };
}
fn preserve<Body>(t, path: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    var before: u8[>..] = [];
    if !read_file(path, before) { t.fail(str("cannot read file: ", path), file, line); }
    Body();
    t.file_equal(path, before, file, line);
}
fn link_file(dir, source: u8[:], dest: u8[:], symbolic: bool) {
    let paths: (const u8[:])[2] = [source, dest]; for path in paths {
        if path.len == 0 || path == "." || path == ".." || find(path, "/") >= 0 { dir.test.fail("links require sibling names"); }
    }
    let _, _ = dir.test.expect(["/bin/ln", if symbolic { "-sT" } else { "-T" }, "--", source, dest], ProcessOptions { cwd: dir.root });
}
fn hardlink(dir, source: u8[:], dest: u8[:]) { dir.link_file(source, dest, false); }
fn symlink(dir, source: u8[:], dest: u8[:]) { dir.link_file(source, dest, true); }
fn expect_files(dir, names: const (const u8[:])[:]) {
    // Use NUL separation so a filename containing newlines cannot fake two entries.
    let out, _ = dir.test.expect(["/usr/bin/find", ".", "-mindepth", "1", "-maxdepth", "1", "-printf", "%f\\0"], ProcessOptions { cwd: dir.root });
    var count = 0;
    for name in split(out, 0) {
        if name.len == 0 { continue; }
        var matched = false;
        for wanted in names { if wanted == name { matched = true; break; } }
        if !matched { dir.test.fail(str("unexpected file: ", name)); }
        count++;
    }
    dir.test.equal(count, names.len);
}
