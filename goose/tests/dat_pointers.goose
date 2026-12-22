import binary;
import game from "../game";
import std;

fn pointer(out: u8[>..]&, word: i64, value: i64) {
    if word == 4 { binary::write_u32le(out, value as u32); }
    else { binary::write_i64le(out, value); }
}

fn numeric(word: i64) {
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
        if table.width != word + 4 || table.count != count { abort("numeric pointer width"); }
        for i in count {
            let left = table.cells(i, fields[0]); let right = table.cells(i, fields[1]);
            if left.integer(0) != i * 12500 - 100000 || right.integer(0) != 100000 - i * 12500 { abort("integer pointer round trip"); }
        }
        if count == 0 {
            for cutoff in 12 { if game::open_dat(raw[..cutoff], fields, word).width != 0 { abort("truncated empty table"); } }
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
            if short.valid(0, fields[1]) { abort("short numeric target"); }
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
    if !ok || table.width != word + 4 || scale != -0.00390625 || target.integer(0) != 0x12bb { abort("separator overlaps values"); }
}

fn strings(word: i64) {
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
    if !ok || items.count != 4 || items.data.len != word * 4 { abort("string list size"); }
    for expected, i in ["", "café", "日本語", "a"] {
        let offset = items.integer(i);
        let text, found = table.string_at(offset);
        if !found || offset != 8 + word * 4 + offsets[i] || text != expected { abort("string list target"); }
    }
}

fn main() {
    for word in [4, 8] { numeric(word); strings(word); }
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
        if table.count != 1 || table.valid(0, fields[0]) { abort(kind); }
    }
    let fields = game::layout("Level:int Unused:ref|string", 4);
    let table = game::open_dat("\x01\x00\x00\x00*\x00\x00\x00\x08\x00\x00\x00\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb", fields, 4);
    let level = table.cells(0, fields[0]);
    if level.integer(0) != 42 || table.valid(0, fields[1]) { abort("unused string read"); }
    var empty: game::Column[>..] = [];
    if game::open_dat("\x01\x00\x00\x00\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb", empty, 4).width != 0 { abort("empty row"); }
}
