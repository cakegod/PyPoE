import std;
import storage from "../storage";
import game from "../game";
import gems from "../gems";
import testing;

fn check_text<T>(t: T&, actual: u8[:], wanted: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, wanted, "", Site { file, line });
}
