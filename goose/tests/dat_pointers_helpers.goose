import binary;
import game from "../game";
import std;
import testing;

fn pointer(out: u8[>..]&, word: i64, value: i64) {
    if word == 4 { binary::write_u32le(out, value as u32); }
    else { binary::write_i64le(out, value); }
}

fn pointer_numeric<T>(t: T&, word: i64) {
    let fields = game::layout("Count:int Target:ref|int", word);
    for count in 17 {
        var raw: u8[>..] = [];
        binary::write_u32le(raw, count as u32);
        for i in count {
            binary::write_i32le(raw, (i * 12500 - 100000) as i32);
            pointer(raw, word, 8 + i * 4);
        }
        raw.resize(raw.len + 8, 0xbb);
        for i in count { binary::write_i32le(raw, (100000 - i * 12500) as i32); }
        let table = game::open_dat(raw, fields, word);
        t.equal(table.width, word + 4);
        t.equal(table.count, count);
        for i in count {
            let left = table.cells(i, fields[0]); let right = table.cells(i, fields[1]);
            t.equal(left.integer(0), i * 12500 - 100000);
            t.equal(right.integer(0), 100000 - i * 12500);
        }
        if count == 0 {
            for cutoff in 12 { t.equal(game::open_dat(raw[..cutoff], fields, word).width, 0); }
        }
    }
    for off in 8..1001 {
        var raw: u8[>..] = [];
        binary::write_u32le(raw, 1);
        binary::write_i32le(raw, 5);
        pointer(raw, word, off);
        raw.resize(raw.len + 8, 0xbb);
        for size in 4 {
            let short = game::open_dat(raw, fields, word);
            t.check(!short.valid(0, fields[1]));
            raw.push(0);
        }
    }
    let overlap = game::layout("Target:ref|int Scale:float", word);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    pointer(data, word, 8);
    binary::write_f32le(data, -0.00390625);
    data.resize(data.len + 8, 0xbb);
    binary::write_i32le(data, 0x12bb);
    let table = game::open_dat(data, overlap, word);
    let amount = table.cells(0, overlap[1]); let target = table.cells(0, overlap[0]);
    let scale, ok = amount.number(0);
    t.check(ok);
    t.equal(table.width, word + 4);
    t.equal(scale, -0.00390625);
    t.equal(target.integer(0), 0x12bb);
}

fn pointer_strings<T>(t: T&, word: i64) {
    let fields = game::layout("Words:ref|list|ref|string", word);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    pointer(data, word, 4);
    pointer(data, word, 8);
    data.resize(data.len + 8, 0xbb);
    let offsets = [0, 4, 16, 26];
    for off in offsets { pointer(data, word, 8 + word * 4 + off); }
    for unit in [0, 0, 99, 97, 102, 233, 0, 0, 0x65e5, 0x672c, 0x8a9e, 0, 0, 97, 0, 0] { binary::write_u16le(data, unit as u16); }
    let table = game::open_dat(data, fields, word);
    let items, ok = table.list(0, fields[0]);
    t.check(ok);
    t.equal(items.count, 4);
    t.equal(items.data.len, word * 4);
    for expected, i in ["", "café", "日本語", "a"] {
        let offset = items.integer(i);
        let text, found = table.string_at(offset);
        t.check(found);
        t.equal(offset, 8 + word * 4 + offsets[i]);
        t.equal(text, expected);
    }
}
