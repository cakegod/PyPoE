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
// Returns status, stdout, stderr. -2 means timeout, -3 output limit.
fn command(t, argv: const (const u8[:])[:], input: u8[:] = "", cwd: u8[:] = "", timeout_ms: i64 = 10000, limit: i64 = 65536, environment: const (const u8[:])[:] = []) -> i64, u8[>..], u8[>..] {
    if argv.len == 0 || argv[0].len == 0 || timeout_ms < 1 || timeout_ms > 86400000 || limit < 1 || find(cwd, "\0") >= 0 { t.fail("invalid command arguments"); }
    var out: u8[>..] = []; var err: u8[>..] = [];
    out.resize(limit, 0); err.resize(limit, 0);
    var sizes = [0, 0];
    let status = gt_spawn(packed_strings(t, argv), str(cwd, "\0"), input, packed_strings(t, environment), out, err, sizes, timeout_ms);
    if status == -1 { t.fail(str("cannot start or capture ", argv[0])); }
    return status as i64, str(out[..sizes[0]]), str(err[..sizes[1]]);
}
// Named arguments for integration tests. Keep the low-level command function
// for callers that inspect signals, deadlines or output truncation directly.
struct Command {
    input:       const u8[:]            = "",
    cwd:         const u8[:]            = "",
    timeout_ms:  i64                    = 10000,
    limit:       i64                    = 65536,
    environment: const (const u8[:])[:] = [],
}
fn run(t, argv: const (const u8[:])[:], opts: Command) -> i64, u8[>..], u8[>..] {
    return t.command(argv, opts.input, opts.cwd, opts.timeout_ms, opts.limit, opts.environment);
}
fn expect(t, argv: const (const u8[:])[:], opts: Command, expected: i64 = 0) -> u8[>..], u8[>..] {
    let status, out, err = t.run(argv, opts);
    if status == -2 { t.fail(str(argv[0], ": timed out after ", opts.timeout_ms, " ms")); }
    if status == -3 { t.fail(str(argv[0], ": output exceeded ", opts.limit, " bytes per stream")); }
    if status != expected { t.fail(str(argv[0], ": expected exit ", expected, ", got ", status, ": ", err)); }
    return out, err;
}
fn sandbox(t) -> u8[>..] {
    let path = str(t.temp_dir(), "/", t.sandbox_id);
    t.sandbox_id++;
    if is_dir(path) || !make_dir(path) { t.fail(str("cannot create fresh sandbox: ", path)); }
    return path;
}
fn write_fixture(t, root: u8[:], relative: u8[:], data: u8[:]) {
    if find(relative, "\0") >= 0 { t.fail("NUL in fixture path"); }
    for component in split(relative, '/') {
        if component.len == 0 || component == "." || component == ".." { t.fail(str("expected a relative fixture path: ", relative)); }
    }
    for c, i in relative {
        if c == '/' && !make_dir(str(root, "/", relative[..i])) { t.fail(str("cannot create fixture directory: ", relative[..i])); }
    }
    if !write_file(str(root, "/", relative), data) { t.fail(str("cannot write fixture: ", relative)); }
}
fn fixture(t, root: u8[:], relative: u8[:], data: u8[:]) -> u8[>..] {
    t.write_fixture(root, relative, data); return str(root, "/", relative);
}
fn reject(t, argv: const (const u8[:])[:], hint: u8[:], code: i64 = 1, opts: Command = Command {}, file: u8[:] = src_file(), line: i64 = src_line()) {
    if code < 1 || code > 255 || hint.len == 0 { t.fail("expected nonzero status and diagnostic", file, line); }
    let out, err = t.expect(argv, opts, code);
    t.empty(out, file, line); t.contains(err, hint, file, line);
}
