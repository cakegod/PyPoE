import std;
import os;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";

fn capture_at(t, tmp: u8[:], command: u8[:], code: i64, encoding: u8[:] = "", timeout_ms: i64 = 10000) -> u8[>..], u8[>..] {
    var root: u8[>..] = [];
    t.truth(env("PYPOE_TEST_REPO", root));

    let parse = starts_with(command, "@parse|");
    let exe = str(root, if parse { "/.cache/goose/arguments" } else { "/.cache/goose/pypoe" });
    var argv: (const u8[:])[>..] = [];
    argv.push(exe[..]);
    if parse { argv.push("--parse-only"); }
    for part in split(if parse { command[7..] } else { command }, '|') { argv.push(part); }
    let home = str("HOME=", tmp); let profile = str("USERPROFILE=", tmp); let data = str("APPDATA=", tmp);
    var environment: (const u8[:])[>..] = ["LANG=C.UTF-8", home[..], profile[..], data[..]];
    if encoding.len > 0 { environment.push(encoding); }
    return t.expect(argv, ProcessOptions { cwd: tmp, timeout_ms: timeout_ms, limit: 262144, environment: environment }, code);
}
fn capture(t, command: u8[:], code: i64) -> u8[>..], u8[>..] { return capture_at(t, t.sandbox(), command, code); }
struct Client { test: Test&, index: i64 = 0 }
fn folder(s) -> u8[>..] { str(s.test.temp_dir(), "/", s.index) }
fn install(s, path: u8[:], data: u8[:]) {
    let dir = s.folder();
    s.test.truth(make_dir(dir));
    s.test.write_fixture(dir, path, data);
}
fn run<T>(s: T&, cmd: u8[:], code: i64 = 0, encoding: u8[:] = "") -> u8[>..], u8[>..] {
    let dir = s.folder(); s.index++;
    s.test.truth(make_dir(dir));
    return capture_at(s.test, dir, cmd, code, encoding);
}
fn failure<T>(s: T&, cmd: u8[:], code: i64, reason: u8[:]) -> u8[>..] {
    let out, err = s.run(cmd, code);
    s.test.equal(out.len, 0); if find(err, reason) < 0 { s.test.fail(str(cmd, ": expected ", reason, ", got ", err)); } s.test.excludes(err, "Traceback"); return err;
}
