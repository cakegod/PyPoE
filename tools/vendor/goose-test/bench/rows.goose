import testing from "../testing";
import process from "../process";
// m5 benchmark: independent rows in one test function run serially.
fn test_rows(t: Test&) {
    for i in 4 {
        t.named(str("row", i)) {
            let _, _ = t.expect(["/bin/sleep", "0.25"], ProcessOptions {});
        };
    }
}
