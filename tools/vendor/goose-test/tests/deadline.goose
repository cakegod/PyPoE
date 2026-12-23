import testing from "../testing";
import process from "../process";
import os;
fn test_child(t: Test&) {
    var marker: u8[>..] = [];
    t.truth(env("GT_MARKER", marker));
    let _, _ = t.expect(["/bin/sh", "-c", "sleep 1.3; touch \"$1\"", "sh", marker[..]], ProcessOptions { timeout_ms: 5000 });
}
