import fixtures_dat from "./fixtures_dat";
import std;
import binary;
import dictionary;
import os;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing;
import process;

fn check_text<T>(t: T&, actual: u8[:], expected: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, expected, "", Site { file, line });
}

fn col_text(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "ref|string", offset, 8, 8, game::Kind.Text, false };
}
fn col_ref(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "ref|out", offset, 8, 8, game::Kind.Ref, false };
}
fn col_int(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "int", offset, 4, 4, game::Kind.Signed, false };
}
fn col_list(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "ref|list|ref|out", offset, 16, 8, game::Kind.Ref, true };
}

fn write_it<T>(t: T&, root: u8[:], relative: u8[:], text: u8[:]) {
    var data: u8[>..] = [];
    data.push(0xff); data.push(0xfe);
    each_utf8(text) { cp => binary::write_u16le(data, cp as u16); };
    t.fixture(relative, data, Scratch.At { root });
}
