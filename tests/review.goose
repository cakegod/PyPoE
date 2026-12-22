import testing from "../testing";
import std;
import os;
struct Result { n: i64 }
fn name(id: i64) -> i64 { return id; }
fn test_collision(t: Test&) { let r = Result { 1 }; t.equal(name(r.n), 1); }
fn test_double(t: Test&) { t.named("same") { t.truth(true); }; t.named("same") { t.truth(true); }; }
fn test_mixed(t: Test&) { t.named("a") { t.fail("oops"); }; t.skip("later"); }
fn test_partial(t: Test&) { t.named("a") { t.truth(true); }; t.fail("parent"); }
fn test_report(t: Test&) { t.fail("雪\x01\x80\xc2\x80\xed\xa0\x80\xef\xbf\xbf\xf4\x90\x80\x80\xef\xbf\xbd\xe2\x82"); }
fn test_abort_again(t: Test&) { abort("bad\xff"); }
fn test_later(t: Test&) { t.truth(true); }
