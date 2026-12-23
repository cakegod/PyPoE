import testing from "../testing";
import os;
import std;
fn test_property(t: Test&) {
    var fixes: u8[>..] = [];
    if env("GT_PROPERTY_FIX", fixes) {}
    var small: u8[>..] = [];
    let n = if env("GT_PROPERTY_SMALL", small) && small.len > 0 { 2 } else { 4 };
    let fix_seed1_case1 = find(fixes, "1") >= 0;
    let fix_seed2_case2 = find(fixes, "2") >= 0;
    t.generated(n) { i =>
        let bad = (t.seed == 1 && i == 1 && !fix_seed1_case1) || (t.seed == 2 && i == 2 && !fix_seed2_case2);
        t.truth(!bad);
    };
}
