import testing from "../../testing";
import process from "../../process";
// M7: t.expect failures show argv, cwd, env mode, stdout/stderr and bounded
// tails with an explicit omitted-byte marker.
fn test_diag(t: Test&) {
    let out, err = t.expect(["/bin/sh", "-c", "printf out; printf err >&2; exit 3"],
        ProcessOptions { cwd: "/tmp", environment: ["GT_FLAG=1"] }, 0);
}
fn test_long(t: Test&) {
    let out, err = t.expect(["/bin/sh", "-c", "i=0; while [ $i -lt 3000 ]; do printf x; i=$((i+1)); done; exit 5"],
        ProcessOptions { cwd: "/tmp" }, 0);
}
