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
fn packed_strings(t, strings: const u8[:][:]) -> u8[>..] {
    var result: u8[>..] = [];
    for value in strings {
        if find(value, "\0") >= 0 { t.fail("NUL in argument"); }
        result.append(value); result.push(0);
    }
    return result;
}
// Returns status, stdout, stderr. -2 means timeout, -3 output limit.
fn command(t, argv: const u8[:][:], input: u8[:] = "", cwd: u8[:] = "", timeout_ms: i64 = 10000, limit: i64 = 65536, environment: const u8[:][:] = []) -> i64, u8[>..], u8[>..] {
    if argv.len == 0 || argv[0].len == 0 || timeout_ms < 1 || timeout_ms > 86400000 || limit < 1 || find(cwd, "\0") >= 0 { t.fail("invalid command arguments"); }
    var out: u8[>..] = []; var err: u8[>..] = [];
    out.resize(limit, 0); err.resize(limit, 0);
    var sizes = [0, 0];
    let status = gt_spawn(packed_strings(t, argv), str(cwd, "\0"), input, packed_strings(t, environment), out, err, sizes, timeout_ms);
    if status == -1 { t.fail(str("cannot start or capture ", argv[0])); }
    return status as i64, str(out[..sizes[0]]), str(err[..sizes[1]]);
}
