import testing from "../testing";
import std;
import os;
fn test_exit(t: Test&) { exit(0); }
fn test_spin(t: Test&) { while clock_ns() > 0 {} }
fn test_bytes(t: Test&) { t.fail("bad:\xe2\x82\xff\0\x1b<&\""); }
fn test_empty(t: Test&) {}
fn test_healthy(t: Test&) { t.equal(4, 4); }
fn test_binary(t: Test&) { t.bytes_equal("x\nÅ\xff", "x\nÅ\xbb"); }
fn test_count(t: Test&) { t.expect_assertions(2); t.truth(true); }
fn test_case_count(t: Test&) { t.expect_cases(2); t.cases(1) { i => t.equal(i, 0); }; }
fn test_json(t: Test&) { t.json_equal("[1,2]", "[2,1]"); }
fn test_duplicate_json(t: Test&) { t.json_equal("{\"x\":1,\"x\":1}", "{\"x\":1,\"x\":1}"); }
fn test_context(t: Test&) {
    t.context("input", 42) { t.check_bytes("a!bcd") { data => find(data, "!") < 0 }; };
}
