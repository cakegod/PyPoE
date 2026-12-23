import binary;
import game from "../game";
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn word(out: u8[>..]&, width: i64, n: i64) {
    if width == 4 { binary::write_u32le(out, n as! u32); }
    else { binary::write_i64le(out, n); }
}

fn packed<T>(t: T&, width: i64, kind: u8[:], size: i64, sample: i64, expected_kind: game::Kind) {
    let description = str("Numbers:ref|list|", kind);
    let columns = game::layout(description, width);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    word(data, width, 3);
    word(data, width, 8);
    data.resize(data.len + 8, 0xbb);
    for value in [sample, 0, sample] {
        if kind == "float" { binary::write_f32le(data, value); }
        else if kind == "double" { binary::write_f64le(data, value); }
        else { for i in size { data.push((value >> (i * 8)) as! u8); } }
    }
    let table = game::open_dat(data, columns, width);
    let items, ok = table.list(0, columns[0]);
    t.equal(ok, true);
    t.equal(items.count, 3);
    t.equal(items.size, size);
    t.equal(items.kind, expected_kind);
    for value, i in [sample, 0, sample] {
        t.equal(items.missing(i), false);
        if expected_kind == game::Kind.Float {
            let number, good = items.number(i);
            t.equal(good, true);
            t.equal(number, value as f64);
        } else {
            t.equal(items.integer(i), value);
        }
    }
    let short = game::open_dat(data[..data.len - 1], columns, width);
    t.equal(short.valid(0, columns[0]), false);
}

fn nulls<T>(t: T&, width: i64) {
    let columns = game::layout("Values:ref|list|int Missing:int Amount:float Foreign:ref|out Empty:ref|list|int Key:uint", width);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    word(data, width, 2);
    word(data, width, 8);
    binary::write_i32le(data, -16843010);
    binary::write_f32le(data, -16843010.0);
    data.resize(data.len + width, 0xfe);
    data.resize(data.len + 3 * width, 0);
    binary::write_u32le(data, 0xffffffff);
    data.resize(data.len + 8, 0xbb);
    binary::write_i32le(data, -3);
    binary::write_i32le(data, 0);
    let table = game::open_dat(data, columns, width);
    let values, ok = table.list(0, columns[0]);
    let empty, valid = table.list(0, columns[4]);
    let amount = table.cells(0, columns[2]);
    let number, good = amount.number(0);
    t.equal(ok, true);
    t.equal(values.count, 2);
    t.equal(values.integer(0), -3);
    t.equal(values.integer(1), 0);
    t.equal(valid, true);
    t.equal(empty.count, 0);
    t.equal(good, true);
    t.equal(number, -16843010.0);
    t.equal(amount.missing(0), false);
    for i in [1, 3, 5] {
        let cell = table.cells(0, columns[i]);
        t.context("column", columns[i].name) {
            t.equal(cell.count, 1);
            t.equal(cell.missing(0), true);
        };
    }
}

fn mixed_numbers<T>(t: T&) {
    let fields = game::layout("Amount:float Missing:int Amounts:ref|list|double", 4);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    binary::write_f32le(data, -16843010.0);
    binary::write_i32le(data, -16843010);
    binary::write_u32le(data, 2);
    binary::write_u32le(data, 8);
    data.resize(data.len + 8, 0xbb);
    binary::write_f64le(data, -16843010.0);
    binary::write_f64le(data, 4294967295.0);
    let table = game::open_dat(data, fields, 4);
    let amount = table.cells(0, fields[0]);
    let missing = table.cells(0, fields[1]);
    let scalar, valid = amount.number(0);
    let values, found = table.list(0, fields[2]);
    t.equal(valid, true);
    t.equal(scalar, -16843010.0);
    t.equal(amount.missing(0), false);
    t.equal(missing.missing(0), true);
    t.equal(found, true);
    t.equal(values.count, 2);
    for expected, i in [-16843010.0, 4294967295.0] {
        let n, ok = values.number(i);
        t.equal(ok, true);
        t.equal(values.missing(i), false);
        t.equal(n, expected);
    }
}

fn alignment<T>(t: T&) {
    let fields = game::layout("Empty:ref|list|int Number:uint Values:ref|list|uint Missing:uint Label:ref|string", 4);
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    for row in 2 {
        for n in [0, 0xffffffff, 17, 2, 8, 0xffffffff, 16] { binary::write_u32le(raw, n as u32); }
    }
    raw.resize(raw.len + 8, 0xbb);
    binary::write_u32le(raw, 37);
    binary::write_u32le(raw, 0xffffffff);
    for unit in [84, 101, 115, 116, 0, 0] { binary::write_u16le(raw, unit as u16); }
    let table = game::open_dat(raw, fields, 4);
    for row in 2 {
        var empty, good = table.list(row, fields[0]);
        let number = table.cells(row, fields[1]);
        let values, found = table.list(row, fields[2]);
        let missing = table.cells(row, fields[3]);
        let label, valid = table.text(row, fields[4]);
        t.equal(good, true);
        t.equal(empty.count, 0);
        t.equal(number.integer(0), 17);
        t.equal(found, true);
        t.equal(values.count, 2);
        t.equal(values.integer(0), 37);
        t.equal(values.missing(1), true);
        t.equal(missing.missing(0), true);
        t.equal(valid, true);
        t.equal(label, "Test");
        // Changing a borrowed view must not affect the next row.
        empty = values;
    }
}

fn test_mixed_numbers(t: Test&) {
    mixed_numbers(t);
}

fn test_alignment(t: Test&) {
    alignment(t);
}

fn test_packed_kinds(t: Test&) {
    for width in [4, 8] {
        t.named(str("width", width, "_bool")) { packed(t, width, "bool", 1, 1, game::Kind.Flag); };
        t.named(str("width", width, "_byte")) { packed(t, width, "byte", 1, -127, game::Kind.Signed); };
        t.named(str("width", width, "_ubyte")) { packed(t, width, "ubyte", 1, 254, game::Kind.Unsigned); };
        t.named(str("width", width, "_short")) { packed(t, width, "short", 2, -32767, game::Kind.Signed); };
        t.named(str("width", width, "_ushort")) { packed(t, width, "ushort", 2, 65534, game::Kind.Unsigned); };
        t.named(str("width", width, "_int")) { packed(t, width, "int", 4, -2147483647, game::Kind.Signed); };
        t.named(str("width", width, "_uint")) { packed(t, width, "uint", 4, 4294967294, game::Kind.Unsigned); };
        t.named(str("width", width, "_long")) { packed(t, width, "long", 8, -9223372036854775807, game::Kind.Signed); };
        // Unsigned values use the same raw i64 bits as row references.
        t.named(str("width", width, "_ulong")) { packed(t, width, "ulong", 8, -2, game::Kind.Unsigned); };
        t.named(str("width", width, "_float")) { packed(t, width, "float", 4, -16843010, game::Kind.Float); };
        t.named(str("width", width, "_double")) { packed(t, width, "double", 8, 4294967295, game::Kind.Float); };
        t.named(str("width", width, "_nulls")) { nulls(t, width); };
    }
}
