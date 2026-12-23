import testing from "../testing";
import std;
fn inner<T>(t: T&) { t.equal(4, 5); }
fn test_wrong(t: Test&) { defer print("teardown"); inner(t); }
fn test_abort(t: Test&) { abort("contained"); }
fn test_after(t: Test&) { t.truth(true); }
fn test_skip(t: Test&) { t.skip("by design & <optional>"); }
fn test_second_abort(t: Test&) { abort("second fault"); }
fn test_last(t: Test&) { t.equal(7, 7); }
