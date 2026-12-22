import testing from "../testing";
import os;
fn test_retry(t: Test&) {
    var flag: u8[>..] = [];
    if env("GT_REPRODUCE", flag) { t.fail("expected for history check"); }
}
fn test_other(t: Test&) { t.truth(true); }
