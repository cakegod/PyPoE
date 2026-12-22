import testing from "../testing";
import std;
// fn test_comment() {}
/* nested /* fn test_nested() {} */ comment */
fn test_identity(t: Test&) {
    let text = "fn test_quoted() {}";
    t.contains(text, "quoted");
    t.excludes(text, "missing");
    t.cases(10) { i => t.equal(i + i, i * 2); };
}
fn test_bits(t: Test&) {
    t.property(1000) { r =>
        let n = rand_u64(r);
        t.equal((n >> 1) << 1, n & ~(1 as u64));
    };
}
