import std;
import os;
import testing from "../testing";
extern fn gt_spawn(argv: const u8[:], directory: const u8[:], input: const u8[:], environment: const u8[:], output: u8[:], errors: u8[:], sizes: i64[:], timeout: i64, clear_env: i32) -> i32;

fn packed_strings(t, strings: const (const u8[:])[:]) -> u8[>..] {
    var result: u8[>..] = [];
    for value in strings {
        if find(value, "\0") >= 0 { t.fail_raw("NUL in argument"); }
        result.append(value); result.push(0);
    }
    return result;
}
fn quote_arg(value: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    if value.len == 0 { return str("''"); }
    var simple = true;
    for c in value {
        if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.' || c == '/' || c == ':') { simple = false; break; }
    }
    if simple { return str(value); }
    out.push('\'');
    for c in value {
        if c == '\'' { out.append("'\\''"); }
        else { out.push(c); }
    }
    out.push('\'');
    return out;
}
fn argv_display(argv: const (const u8[:])[:]) -> u8[>..] {
    var out: u8[>..] = [];
    for value, i in argv {
        if i > 0 { out.push(' '); }
        out.append(quote_arg(value));
    }
    return out;
}
fn env_display(environment: const (const u8[:])[:], clear: bool) -> u8[>..] {
    var out: u8[>..] = [];
    if clear { out.append("replace"); } else { out.append("inherit+overlay"); }
    if environment.len == 0 { out.append(" []"); return out; }
    out.append(" [");
    for value, i in environment {
        if i > 0 { out.append(", "); }
        let key, _, valid = split_once(value, '=');
        out.append(if valid { quote_arg(key) } else { str("<invalid>") });
    }
    out.push(']');
    return out;
}
fn stream_preview(data: u8[:], name: u8[:]) -> u8[>..] {
    let limit = 1024;
    var out: u8[>..] = [];
    format(out, name, " (", data.len, " bytes): ");
    if data.len <= limit + 512 { out.append(data); return out; }
    out.append(data[..limit]);
    format(out, "\n... [", data.len - limit - 512, " bytes omitted] ...\n");
    out.append(data[data.len - 512..]);
    return out;
}
fn cwd_display(cwd: u8[:]) -> u8[>..] {
    if cwd.len > 0 { return str(cwd); }
    var pwd: u8[>..] = [];
    if env("PWD", pwd) && pwd.len > 0 { return str(pwd, " (inherited)"); }
    return str("(inherited)");
}
fn failure_context(t, argv: const (const u8[:])[:], opts: ProcessOptions, out: u8[:], err: u8[:]) -> u8[>..] {
    var text: u8[>..] = [];
    format(text, "\n  argv: ", argv_display(argv), "\n  cwd: ", cwd_display(opts.cwd), "\n  env: ", env_display(opts.environment, opts.clear_environment));
    format(text, "\n  ", stream_preview(out, "stdout"));
    format(text, "\n  ", stream_preview(err, "stderr"));
    var scratch: u8[>..] = [];
    if env("GOOSE_TEST_KEEP", scratch) && scratch == "1" {
        var kept: u8[>..] = [];
        if env("GOOSE_TEST_SCRATCH", kept) { format(text, "\n  preserved scratch: ", kept); }
    }
    return text;
}
fn invoke_process(t, argv: const (const u8[:])[:], input: u8[:], cwd: u8[:], timeout_ms: i64, limit: i64, environment: const (const u8[:])[:], clear: bool) -> i64, u8[>..], u8[>..] {
    if argv.len == 0 || argv[0].len == 0 || timeout_ms < 1 || timeout_ms > 86400000 || limit < 1 || find(cwd, "\0") >= 0 { t.fail_raw("invalid command arguments"); }
    var out: u8[>..] = []; var err: u8[>..] = [];
    out.resize(limit, 0); err.resize(limit, 0);
    var sizes = [0, 0];
    let status = gt_spawn(packed_strings(t, argv), str(cwd, "\0"), input, packed_strings(t, environment), out, err, sizes, timeout_ms, if clear { 1 } else { 0 });
    if status == -4 { exit(124); }
    if status == -1 { t.fail_raw(str("cannot start or capture ", argv[0], "\n  argv: ", argv_display(argv), "\n  cwd: ", cwd_display(cwd), "\n  env: ", env_display(environment, clear), "\n  stdout (0 bytes): \n  stderr (0 bytes): ")); }
    return status as i64, str(out[..sizes[0]]), str(err[..sizes[1]]);
}
// Low-level compatibility boundary: signals use legacy 128+signal encoding.
// Returns status, stdout, stderr. -2 means timeout, -3 output limit.
// Nonempty environment replaces the whole environment for this legacy call.
fn command(t, argv: const (const u8[:])[:], input: u8[:] = "", cwd: u8[:] = "", timeout_ms: i64 = 10000, limit: i64 = 65536, environment: const (const u8[:])[:] = []) -> i64, u8[>..], u8[>..] {
    let status, out, err = t.invoke_process(argv, input, cwd, timeout_ms, limit, environment, environment.len > 0);
    return if status < -128 { -status } else { status }, out, err;
}
// Distinguishes signaled status (-128-signal) from normal exit and -2/-3 errors.
fn capture(t, argv: const (const u8[:])[:], input: u8[:] = "", cwd: u8[:] = "", timeout_ms: i64 = 10000, limit: i64 = 65536, environment: const (const u8[:])[:] = []) -> i64, u8[>..], u8[>..] {
    return t.invoke_process(argv, input, cwd, timeout_ms, limit, environment, environment.len > 0);
}
// Named arguments for integration tests. Environment entries overlay the
// ambient environment by default; clear_environment selects replace mode.
struct ProcessOptions {
    input:             const u8[:]            = "",
    cwd:               const u8[:]            = "",
    timeout_ms:        i64                    = 10000,
    limit:             i64                    = 65536,
    environment:       const (const u8[:])[:] = [],
    clear_environment: bool                   = false,
}
fn run(t, argv: const (const u8[:])[:], opts: ProcessOptions) -> i64, u8[>..], u8[>..] {
    return t.invoke_process(argv, opts.input, opts.cwd, opts.timeout_ms, opts.limit, opts.environment, opts.clear_environment);
}
fn expect(t, argv: const (const u8[:])[:], opts: ProcessOptions, expected: i64 = 0, reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) -> u8[>..], u8[>..] {
    record(t);
    let status, out, err = t.invoke_process(argv, opts.input, opts.cwd, opts.timeout_ms, opts.limit, opts.environment, opts.clear_environment);
    if status >= 0 && status == expected { return out, err; }
    let context = failure_context(t, argv, opts, out, err);
    let suffix = if reason.len > 0 { str(" [", reason, "]") } else { str("") };
    if status < -128 { t.fail_raw(str("terminated by signal ", -128 - status, suffix, context), file, line); }
    if status == -2 { t.fail_raw(str("timed out after ", opts.timeout_ms, " ms", suffix, context), file, line); }
    if status == -3 { t.fail_raw(str("output exceeded ", opts.limit, " bytes per stream", suffix, context), file, line); }
    if status != expected { t.fail_raw(str("expected exit ", expected, ", got ", status, suffix, context), file, line); }
    return out, err;
}
fn reject(t, argv: const (const u8[:])[:], hint: u8[:], code: i64 = 1, opts: ProcessOptions = ProcessOptions {}, file: u8[:] = src_file(), line: i64 = src_line()) {
    if code < 1 || code > 255 || hint.len == 0 { t.fail_raw("expected nonzero status and diagnostic", file, line); }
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
// Path-based link helpers accept arbitrary source and destination paths.
fn symlink_path(t, source: u8[:], dest: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) -> u8[>..] {
    let _, _ = t.expect(["/bin/ln", "-s", "--", source, dest], ProcessOptions {}, 0, file, line);
    return str(dest);
}
fn hardlink_path(t, source: u8[:], dest: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) -> u8[>..] {
    let _, _ = t.expect(["/bin/ln", "--", source, dest], ProcessOptions {}, 0, file, line);
    return str(dest);
}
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
fn expect(t, argv: const (const u8[:])[:], reason: u8[:] = "", file: u8[:] = src_file(), line: i64 = src_line()) -> u8[>..], u8[>..] {
    return t.expect(argv, ProcessOptions {}, 0, reason, file, line);
}
fn expect(t, argv: const (const u8[:])[:], opts: ProcessOptions, expected: i64, file: u8[:], line: i64, reason: u8[:] = "") -> u8[>..], u8[>..] {
    return t.expect(argv, opts, expected, reason, file, line);
}
