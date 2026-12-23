import testing from "../testing";
import process from "../process";
import std;
import os;
fn test_arguments(t: Test&) {
    let dir = t.temp_dir();
    t.truth(!file_exists(str(dir, "/done")));
    let code, out, err = t.command(["/bin/sh", "-c", "printf '%s|%s|%s' \"$1\" \"$2\" \"$LANG\"; cat; echo bad >&2; touch done; exit 7", "test", "", "$(false) 雪"], "!", dir, 10000, 65536, ["LANG=changed"]);
    t.equal(code, 7); t.equal(out, "|$(false) 雪|changed!"); t.equal(err, "bad\n");
    t.truth(file_exists(str(dir, "/done")));
}
fn test_limits(t: Test&) {
    let timeout, _, _ = t.command(["sleep", "2"], "", "", 30);
    t.equal(timeout, -2);
    let large, _, _ = t.command(["yes"], "", "", 10000, 256);
    t.equal(large, -3);
}
fn test_streams(t: Test&) {
    let code, out, err = t.command(["/bin/sh", "-c", "head -c 131072 /dev/zero >&2 & head -c 131072 /dev/zero; wait"], "", "", 5000, 131072);
    t.equal(code, 0); t.equal(out.len, 131072); t.equal(err.len, 131072);
    let signal, _, _ = t.command(["/bin/sh", "-c", "kill -TERM $$"]);
    t.equal(signal, 143);
    let late, _, _ = t.command(["/bin/sh", "-c", "exec 1>&- 2>&-; sleep 2"], "", "", 30);
    t.equal(late, -2);
}
fn test_exit_status(t: Test&) {
    let code, out, err = t.run(["/bin/sh", "-c", "kill -TERM $$"], ProcessOptions {});
    t.equal(code, -143); t.empty(out); t.empty(err);
    let normal, normal_err = t.expect(["/bin/sh", "-c", "exit 143"], ProcessOptions {}, 143);
    t.empty(normal); t.empty(normal_err);
}
fn test_large_input(t: Test&) {
    var input: u8[>..] = [];
    for i in 262144 { input.push((i % 251) as u8); }
    let data = input[..];
    let code, out, err = t.run(["/bin/cat"], ProcessOptions { input: data, limit: 300000, timeout_ms: 5000 });
    t.equal(code, 0); t.equal(out.len, data.len); t.bytes_equal(out, data); t.empty(err);
}
fn test_options(t: Test&) {
    let tmp = t.sandbox();
    let second = t.sandbox();
    t.truth(tmp != second);
    t.write_fixture(tmp, "inputs/one.txt", "hello");
    let code, out, err = t.run(["/bin/cat", "inputs/one.txt"], ProcessOptions { cwd: tmp, limit: 5 });
    t.equal(code, 0); t.equal(out, "hello"); t.equal(err.len, 0);
    let back, empty = t.expect(["/bin/cat"], ProcessOptions { input: "bytes\0more", timeout_ms: 500 });
    t.equal(back, "bytes\0more"); t.equal(empty.len, 0);
}
