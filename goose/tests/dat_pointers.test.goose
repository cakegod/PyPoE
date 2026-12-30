import binary;
import game from "../game";
import std;
import testing;
import .dat_pointers_helpers;

fn pointer_numeric(t: Test&) {
    for word in [4, 8] { pointer_numeric(t, word); }
}

fn pointer_strings(t: Test&) {
    for word in [4, 8] { pointer_strings(t, word); }
}

fn pointer_kinds(t: Test&) {
    for kind in ["ref|int", "ref|string", "ref|list|int"] {
        let description = str("Test:", kind);
        let fields = game::layout(description, 4);
        var data: u8[>..] = [];
        binary::write_u32le(data, 1);
        if fields[0].many { binary::write_u32le(data, 1); }
        binary::write_u32le(data, 4);
        data.resize(data.len + 8, 0xbb);
        data.resize(data.len + 8, 0);
        let table = game::open_dat(data, fields, 4);
        {
            t.equal(table.count, 1);
            t.check(!table.valid(0, fields[0]));
        }
    }
    let fields = game::layout("Level:int Unused:ref|string", 4);
    let table = game::open_dat("\x01\x00\x00\x00*\x00\x00\x00\x08\x00\x00\x00\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb", fields, 4);
    let level = table.cells(0, fields[0]);
    t.equal(level.integer(0), 42);
    t.check(!table.valid(0, fields[1]));
    var empty: game::Column[>..] = [];
    t.equal(game::open_dat("\x01\x00\x00\x00\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb", empty, 4).width, 0);
}

fn unterminated_strings(t: Test&) {
    for word in [4, 8] {
        let fields = game::layout("Description:ref|string", word);
        // Python's malformed fixture has one missing terminator byte.
        for invalid in ["a\x00\x00\x00\x00", "a\x00\x00\x00", "a\x00", "\x00\xd8\x00\x00\x00\x00", "\x00\xdc\x00\x00\x00\x00", "a\x00\x00\x00\x00\x00"] {
            var data: u8[>..] = [];
            binary::write_u32le(data, 1);
            pointer(data, word, 8);
            data.push_n(0xbb, 8);
            data.append(invalid);
            let table = game::open_dat(data, fields, word);
            t.equal(table.count, 1);
            let expected = invalid == "a\x00\x00\x00\x00\x00";
            t.equal(table.valid(0, fields[0]), expected);
            let label, readable = table.text(0, fields[0]);
            t.equal(readable, expected);
            if expected { t.equal(label, "a"); }
        }
    }
}
