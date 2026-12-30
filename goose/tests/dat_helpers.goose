import game from "../game";
import binary;
import std;
import testing;

// DAT strings end in two zero units; a single embedded zero is data.
// Single-zero language records and length-bounded CSD text share the decoder.
fn check_text<T>(t: T&, bytes: u8[:], doubled: bool, terminated: bool, s: u8[:], consumed: i64, valid: bool) {
    var pos = 0;
    let out, ok = game::utf16(bytes, pos, doubled, terminated);
    t.equal(out, s);
    t.equal(pos, consumed);
    t.equal(ok, valid);
}
