import binary;
import game from "../game";
import std;

fn word(out: u8[>..]&, width: i64, n: i64) {
    if width == 4 { binary::write_u32le(out, n as! u32); }
    else { binary::write_i64le(out, n); }
}

fn packed(width: i64, kind: u8[:], size: i64, sample: i64, expected_kind: game::Kind) {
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
    if !ok || items.count != 3 || items.size != size || items.kind != expected_kind { abort(kind); }
    for value, i in [sample, 0, sample] {
        if items.missing(i) { abort(str("false null: ", kind)); }
        if expected_kind == game::Kind.Float {
            let number, good = items.number(i);
            if !good || number != value { abort(kind); }
        } else if items.integer(i) != value { abort(kind); }
    }
    let short = game::open_dat(data[..data.len - 1], columns, width);
    if short.valid(0, columns[0]) { abort(str("truncated ", kind)); }
}

fn nulls(width: i64) {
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
    if !ok || values.count != 2 || values.integer(0) != -3 || values.integer(1) != 0 || !valid || empty.count != 0 { abort("list alignment"); }
    if !good || number != -16843010.0 || amount.missing(0) { abort("float sentinel"); }
    for i in [1, 3, 5] {
        let cell = table.cells(0, columns[i]);
        if cell.count != 1 || !cell.missing(0) { abort(columns[i].name); }
    }
}

fn mixed_numbers() {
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
    if !valid || scalar != -16843010.0 || amount.missing(0) || !missing.missing(0) || !found || values.count != 2 { abort("mixed nulls"); }
    for expected, i in [-16843010.0, 4294967295.0] {
        let n, ok = values.number(i);
        if !ok || values.missing(i) || n != expected { abort("double sentinel"); }
    }
}

fn alignment() {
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
        if !good || empty.count != 0 || number.integer(0) != 17 || !found || values.count != 2 || values.integer(0) != 37 || !values.missing(1) || !missing.missing(0) || !valid || label != "Test" { abort("mixed list alignment"); }
        // Changing a borrowed view must not affect the next row.
        empty = values;
    }
}

fn main() {
    mixed_numbers();
    alignment();
    for width in [4, 8] {
        packed(width, "bool", 1, 1, game::Kind.Flag);
        packed(width, "byte", 1, -127, game::Kind.Signed);
        packed(width, "ubyte", 1, 254, game::Kind.Unsigned);
        packed(width, "short", 2, -32767, game::Kind.Signed);
        packed(width, "ushort", 2, 65534, game::Kind.Unsigned);
        packed(width, "int", 4, -2147483647, game::Kind.Signed);
        packed(width, "uint", 4, 4294967294, game::Kind.Unsigned);
        packed(width, "long", 8, -9223372036854775807, game::Kind.Signed);
        // Unsigned values use the same raw i64 bits as row references.
        packed(width, "ulong", 8, -2, game::Kind.Unsigned);
        packed(width, "float", 4, -16843010, game::Kind.Float);
        packed(width, "double", 8, 4294967295, game::Kind.Float);
        nulls(width);
    }
}
