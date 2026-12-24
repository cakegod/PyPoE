namespace game;
import .stats;
import .stat_fractions;
import .descriptions;
import .links;
import .mods;
import .catalog;
import .description;
import .index;
import .reader;
import .passive_rows;
import .equipment_numbers;
import math;
import binary;
import std;

enum Kind { Invalid, Signed, Unsigned, Float, Flag, Text, Ref, IntPointer }
struct Column { name: const u8[:], encoding: const u8[:], offset: i64, size: i64, element: i64, kind: Kind, many: bool }
struct Table { data: const u8[:], columns: Column[:], word: i64, count: i64, width: i64, base: i64 }
struct Cells { data: const u8[:], kind: Kind, count: i64, size: i64, word: i64 }

fn scalar(kind: u8[:], word: i64) -> Kind, i64 {
    if kind == "byte" { return Kind.Signed, 1; }
    if kind == "ubyte" { return Kind.Unsigned, 1; }
    if kind == "bool" { return Kind.Flag, 1; }
    if kind == "short" { return Kind.Signed, 2; }
    if kind == "ushort" { return Kind.Unsigned, 2; }
    if kind == "int" { return Kind.Signed, 4; }
    if kind == "uint" { return Kind.Unsigned, 4; }
    if kind == "float" { return Kind.Float, 4; }
    if kind == "double" { return Kind.Float, 8; }
    if kind == "long" { return Kind.Signed, 8; }
    if kind == "ulong" { return Kind.Unsigned, 8; }
    if kind == "ref|int" { return Kind.IntPointer, word; }
    if kind == "ref|string" { return Kind.Text, word; }
    if kind == "ref|generic" || kind == "ref|self" { return Kind.Ref, word; }
    if kind == "ref|out" { return Kind.Ref, word * 2; }
    return Kind.Invalid, 0;
}

fn checked_layout(description: u8[:], word: i64, table: u8[:]) -> Column[>..], u8[>..] {
    var result: Column[>..] = [];
    var offset = 0;
    for token in words(description) {
        let name, kind, ok = split_once(token, ':');
        let many = starts_with(kind, "ref|list|");
        let field, size = scalar(if many { kind[9..] } else { kind }, word);
        let width = if many { word * 2 } else { size };
        if !ok || size == 0 || (many && field == Kind.IntPointer) {
            result.clear();
            let prefix = if table.len > 0 { str(table, ".", name, ": ") } else { str(name, ": ") };
            return result, str(prefix, "Unknown or unsupported DAT field type '", kind, "'");
        }
        result.push(Column { name, kind, offset, width, size, field, many });
        offset += width;
    }
    return result, str("");
}

fn layout(description: u8[:], word: i64, table: u8[:] = "") -> Column[>..] {
    let columns, error = checked_layout(description, word, table);
    if error.len != 0 { abort(error); }
    return columns;
}

fn at_least(patch: u8[:], version: u8[:]) -> bool {
    if version.len == 0 { return true; }
    let actual = split(patch, '.');
    for part, i in split(version, '.') {
        if i >= actual.len { return false; }
        let a, valid = parse_int(actual[i]);
        let b, ok = parse_int(part);
        if !valid || !ok || a < b { return false; }
        if a > b { return true; }
    }
    return true;
}

// A zero width denotes a failed open, not an empty but well-formed table.
fn open_dat(data: u8[:], columns: Column[:], word: i64) -> Table {
    let table, error = checked_dat(data, columns, word);
    return table;
}

// Schema error codes match Python. Invalid input without a readable header
// is not a schema error. Only prefix reads search beyond the expected stride.
fn checked_dat(data: u8[:], columns: Column[:], word: i64, allow_trailing: bool = false) -> Table, i64 {
    let bad = Table { data, columns, word, 0, 0, 0 };
    if columns.len == 0 { return bad, 3000; }
    if data.len < 12 || (word != 4 && word != 8) { return bad, -1; }
    let last = columns[columns.len - 1];
    let n, ok = binary::read_u32le(data, 0);
    var width = last.offset + last.size;
    if !ok || width <= 0 || n > (data.len - 12) / width { return bad, 3002; }
    var base = 4 + width * n;
    let magic = "\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb";
    if data[base..base + 8] != magic {
        if !allow_trailing || n == 0 { return bad, 3002; }
        let extra = find(data[base..], magic);
        if extra < 0 || extra % n != 0 { return bad, 3002; }
        width += extra / n;
        base += extra;
    }
    return Table { data, columns, word, n, width, base }, 0;
}

fn column(t: Table&, name: u8[:]) -> Column {
    for c in t.columns { if c.name == name { return c; } }
    return Column { "", "", 0, 0, 0, Kind.Invalid, false };
}

fn pointer(data: u8[:], pos: i64, word: i64) -> i64 {
    if word == 4 {
        let n, ok = binary::read_u32le(data, pos);
        if ok { return n; }
    } else {
        let n, ok = binary::read_i64le(data, pos);
        if ok { return n; }
    }
    return -1;
}

fn cells(t: Table&, row: i64, c: Column) -> Cells {
    let bad = Cells { "", Kind.Invalid, 0, 0, t.word };
    if row < 0 || row >= t.count || c.size <= 0 || c.offset < 0 || c.offset > t.width - c.size { return bad; }
    let at = 4 + row * t.width + c.offset;
    if c.kind == Kind.IntPointer {
        let off = pointer(t.data, at, t.word);
        let tail = t.data[t.base..];
        if off < 8 || off > tail.len - 4 { return bad; }
        return Cells { tail[off..off + 4], Kind.Signed, 1, 4, t.word };
    }
    return Cells { t.data[at..at + c.size], c.kind, 1, c.size, t.word };
}

fn list(t: Table&, row: i64, c: Column) -> Cells, bool {
    let cell = cells(t, row, c);
    let bad = Cells { "", Kind.Invalid, 0, 0, t.word };
    if cell.count == 0 || !c.many { return bad, false; }
    let kind = c.kind;
    let size = c.element;
    let n = pointer(cell.data, 0, t.word);
    if size == 0 || n < 0 { return bad, false; }
    if n == 0 { return Cells { "", kind, 0, size, t.word }, true; }
    let off = pointer(cell.data, t.word, t.word);
    let tail = t.data[t.base..];
    if off < 8 || off > tail.len || n > (tail.len - off) / size { return bad, false; }
    return Cells { tail[off..off + n * size], kind, n, size, t.word }, true;
}

fn integer(xs: Cells&, i: i64) -> i64 {
    if i < 0 || i >= xs.count { return -1; }
    let pos = i * xs.size;
    if xs.size == 1 && xs.kind == Kind.Signed { return xs.data[pos] as! i8; }
    if xs.size == 1 { return xs.data[pos]; }
    if xs.size == 2 {
        let n, ok = binary::read_u16le(xs.data, pos);
        if xs.kind == Kind.Signed { return n as! i16; }
        return n;
    }
    if xs.size == 8 && (xs.kind == Kind.Signed || xs.kind == Kind.Unsigned) { return pointer(xs.data, pos, 8); }
    if xs.kind == Kind.Signed { let n, ok = binary::read_i32le(xs.data, pos); return n; }
    if xs.kind == Kind.Unsigned { let n, ok = binary::read_u32le(xs.data, pos); return n; }
    return pointer(xs.data, pos, xs.word);
}

fn missing(xs: Cells&, i: i64) -> bool {
    if i < 0 || i >= xs.count { return true; }
    if xs.size < 4 || xs.kind == Kind.Float { return false; }
    return missing_integer(xs.kind, integer(xs, i));
}

fn missing_integer(kind: Kind, n: i64) -> bool {
    return (kind == Kind.Signed && n == -16843010) || n == 0xfefefefe || n == -0x101010101010102 || n == 0xffffffff;
}

fn number(xs: Cells&, i: i64) -> f64, bool {
    if xs.kind != Kind.Float || i < 0 || i >= xs.count { return 0.0, false; }
    if xs.size == 8 { return binary::read_f64le(xs.data, i * xs.size); }
    let value, ok = binary::read_f32le(xs.data, i * xs.size);
    return value, ok;
}

fn utf16(tail: u8[:], pos: i64&, double_zero: bool, terminated: bool = true) -> u8[>..], bool {
    var out: u8[>..] = [];
    if pos < 0 { return out, false; }
    // Most DAT identifiers are ASCII. Stop before any zero unit: whether it
    // is data or a terminator depends on the caller and the following unit.
    while pos <= tail.len - 8 {
        let a = binary::u16le(tail, pos);
        let b = binary::u16le(tail, pos + 2);
        let c = binary::u16le(tail, pos + 4);
        let d = binary::u16le(tail, pos + 6);
        if (a | b | c | d) >= 128 || a == 0 || b == 0 || c == 0 || d == 0 { break; }
        out.push(a as u8); out.push(b as u8); out.push(c as u8); out.push(d as u8);
        pos += 8;
    }
    while pos <= tail.len - 2 {
        let a = binary::u16le(tail, pos);
        if a > 0 && a < 128 { out.push(a as u8); }
        else if a == 0 && (!double_zero || (pos <= tail.len - 4 && binary::u16le(tail, pos + 2) == 0)) { pos += 2; return out, terminated; }
        else if a >= 0xd800 && a <= 0xdfff {
            if a > 0xdbff || pos > tail.len - 4 { return out, false; }
            let b = binary::u16le(tail, pos + 2);
            if b < 0xdc00 || b > 0xdfff { return out, false; }
            push_utf8(out, 0x10000 + ((a as i64) - 0xd800) * 1024 + (b - 0xdc00));
            pos += 2;
        } else { push_utf8(out, a); }
        pos += 2;
    }
    return out, !terminated && pos == tail.len;
}

fn string_at(t: Table&, off: i64) -> u8[>..], bool {
    if off < 8 || off > t.data.len - t.base { return str(""), false; }
    var pos = t.base + off;
    return utf16(t.data, pos, true);
}

fn text(t: Table&, row: i64, c: Column) -> u8[>..], bool {
    let value = cells(t, row, c);
    if c.many || value.kind != Kind.Text { return str(""), false; }
    return string_at(t, value.integer(0));
}

fn valid(t: Table&, row: i64, c: Column) -> bool {
    if !c.many && c.kind == Kind.Text { let v, ok = text(t, row, c); return ok; }
    if c.many {
        let values, ok = list(t, row, c);
        if !ok { return false; }
        if values.kind == Kind.Text {
            for i in values.count { let v, readable = string_at(t, values.integer(i)); if !readable { return false; } }
        }
        return true;
    }
    return cells(t, row, c).count == 1;
}

struct Language { flags: u32[3], strings: const u8[:][4] }

fn languages(data: u8[:], decoded: u8[>..]&) -> Language[>..], bool {
    var rows: Language[>..] = [];
    let n, ok = binary::read_u32le(data, 0);
    if !ok || n > (data.len - 4) / 24 { return rows, false; }
    var pos = 4;
    for i in n {
        let id, valid = binary::read_u32le(data, pos);
        if !valid || id != i { return rows, false; }
        pos += 4;
        var row = Language { [0, 0, 0], ["", "", "", ""] };
        for j in 4 {
            let value, found = utf16(data, pos, false);
            if !found { return rows, false; }
            let start = decoded.len; decoded.append(value); row.strings[j] = decoded[start..];
        }
        if pos > data.len - 12 { return rows, false; }
        for j in 3 { row.flags[j] = binary::u32le(data, pos); pos += 4; }
        rows.push(row);
    }
    return rows, pos == data.len;
}

// Invalid game or multiplier returns -1. PoE 1 uses nearest-even, PoE 2 half-up.
fn requirement(game_id: i64, level: i64, percent: i64, support: bool) -> i64 {
    if level < 0 || level > 0x7fffffff { return -1; }
    if game_id == 2 {
        if percent < 0 || percent > 0x7fffffff { return -1; }
        let value = (5.0 + (level - 3) * 1.7) * pow(percent / 100.0, 0.9);
        return if value < 3.5 { 0 } else { floor(value + 0.5) as i64 + 4 };
    }
    if game_id != 1 { return -1; }
    let weights = if support { [250, 100, 60, 40] } else { [100, 75, 60, 40] };
    let slopes = if support { [3.39, 1.495, 0.945, 0.6575] } else { [2.1, 1.62, 1.325, 0.924] };
    let offsets = if support { [15.0, 6.0, 3.6, 2.4] } else { [7.75, 6.0, 4.8, 3.2] };
    for weight, i in weights {
        if percent != weight { continue; }
        let raw = level * slopes[i] + offsets[i];
        let lower = floor(raw) as i64;
        let fraction = raw - lower;
        let value = if fraction > 0.5 || (fraction == 0.5 && lower % 2 == 1) { lower + 1 } else { lower };
        return if value < 14 { 0 } else { value };
    }
    return -1;
}

// Steam's folder name contains no patch number. Try supported generations
// newest first, validating both delimiters rather than guessing by file size.
fn detect_build(classes: u8[:], base: u8[:]) -> const u8[:] {
    let catalog = embed_file("../data/schema.tsv");
    let lines = split(catalog, '\n');
    var previous: const u8[:] = "-";
    for i in lines.len {
        let line = lines[lines.len - 1 - i];
        if !starts_with(line, "2\t") { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if !ok || version == previous { continue; }
        previous = version;
        let a = schema(2, version, "ItemClasses");
        let b = schema(2, version, "BaseItemTypes");
        if open_dat(classes, a, 8).width > 0 && open_dat(base, b, 8).width > 0 { return version; }
    }
    return "";
}
