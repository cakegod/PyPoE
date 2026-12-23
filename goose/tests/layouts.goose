import game from "../game";
import binary;
import std;
import testing from "../../tools/vendor/goose-test/testing";

// Expected values are from the independent wire encoder, not a Python decode.
fn check_table<T>(t: T&, name: u8[:], description: u8[:], word: i64, data: u8[:], expected: u8[:]) {
    let columns = game::layout(description, word);
    let table = game::open_dat(data, columns, word);
    t.equal(table.count, 3);
    var out: u8[>..] = [];
    for row in table.count {
        for col in columns {
            var values = table.cells(row, col);
            if col.many {
                let items, ok = table.list(row, col);
                t.equal(ok, true);
                values = items;
                out.push('[');
            }
            for i in values.count {
                if i > 0 { out.append(", "); }
                if values.missing(i) { out.append("None"); }
                else if values.kind == game::Kind.Text {
                    let text, ok = table.string_at(values.integer(i));
                    t.equal(ok, true);
                    out.push('\''); out.append(text); out.push('\'');
                } else if values.kind == game::Kind.Flag {
                    out.append(if values.integer(i) == 1 { "True" } else { "False" });
                } else if values.kind == game::Kind.Float {
                    let value, ok = values.number(i);
                    t.equal(ok, true);
                    t.truth(value == -16843010.0 || value == 12.25);
                    out.append(if value == 12.25 { "12.25" } else { "-16843010.0" });
                } else { format(out, values.integer(i)); }
            }
            if col.many { out.push(']'); }
            out.push('\t');
        }
    }
    t.equal(out, expected);
}

// Build the wire representation from raw schema tokens, without consulting
// layout(), Column widths or any of the decoder's null checks.
fn pointer(out: u8[>..]&, word: i64, v: i64) {
    if word == 4 { binary::write_u32le(out, v as u32); }
    else { binary::write_u64le(out, v as u64); }
}
fn scalar<T>(t: T&, kind: u8[:], i: i64, word: i64, row: u8[>..]&, payload: u8[>..]&, expected: u8[>..]&) {
    let odd = i % 2 == 1;
    if kind == "ref|string" {
        pointer(row, word, payload.len);
        let text = str("列-", i);
        each_utf8(text) { c => binary::write_u16le(payload, c as u16); };
        binary::write_u32le(payload, 0);
        format(expected, "'", text, "'");
    } else if kind == "ref|out" || kind == "ref|generic" {
        let foreign = kind == "ref|out";
        if i % 3 == 0 { row.push_n(0xfe, word); expected.append("None"); }
        else {
            let value = if i % 3 == 2 { 0 } else if foreign { 5 } else { 2 };
            pointer(row, word, value);
            format(expected, value);
        }
        if foreign { row.push_n(0, word); }
    } else if kind == "bool" {
        row.push(if odd { 0 } else { 1 });
        expected.append(if odd { "False" } else { "True" });
    } else if kind == "float" {
        binary::write_f32le(row, if odd { 12.25 } else { -16843010.0 });
        expected.append(if odd { "12.25" } else { "-16843010.0" });
    } else if kind == "long" {
        let value = if odd { -4294967297 } else { 4294967297 };
        binary::write_i64le(row, value);
        format(expected, value);
    } else if kind == "int" || kind == "uint" {
        if i % 3 == 0 { row.push_n((if kind == "int" { 0xfe } else { 0xff }) as u8, 4); expected.append("None"); }
        else {
            let signed = [-10, 42];
            let positive = [0, 17];
            let value = if kind == "int" { signed[i % 3 - 1] } else { positive[i % 3 - 1] };
            binary::write_i32le(row, value as i32);
            format(expected, value);
        }
    } else if kind == "short" || kind == "ushort" || kind == "byte" || kind == "ubyte" {
        let small = ends_with(kind, "byte");
        let limit = if small { 256 } else { 65536 };
        let value = (if odd { limit - 1 } else { 0 }) - (if kind[0] == 'u' { 0 } else { limit / 2 });
        if small { row.push(value as! u8); } else { binary::write_u16le(row, value as! u16); }
        format(expected, value);
    } else { t.fail(kind); }
}
fn sample<T>(t: T&, name: u8[:], description: u8[:], word: i64) {
    var data:     u8[>..] = [];
    var payload:  u8[>..] = [];
    var expected: u8[>..] = [];
    binary::write_u32le(data, 3);
    payload.push_n(0xbb, 8);
    let tokens = words(description);
    for i in 3 {
        for token, j in tokens {
            let label, kind, ok = split_once(token, ':');
            if !ok { t.fail(token); }
            if starts_with(kind, "ref|list|") {
                var items: u8[>..] = [];
                expected.push('[');
                for k in 3 {
                    if k != 0 { expected.append(", "); }
                    scalar(t, kind[9..], i + j + k, word, items, payload, expected);
                }
                expected.push(']');
                pointer(data, word, 3);
                pointer(data, word, payload.len);
                payload.append(items);
            } else { scalar(t, kind, i + j, word, data, payload, expected); }
            expected.push('\t');
        }
    }
    data.append(payload);
    check_table(t, name, description, word, data, expected);
}
fn test_catalog_layouts(t: Test&) {
    for patch, i in ["poe1", "", "1.0.0.1", "1.0.0.4.3", "1.0.0.5.2", "1.0.1.1"] {
        let label: const u8[:] = if patch.len == 0 { "default" } else { patch };
        t.named(label) {
            let tables = game::catalog(if i == 0 { 1 } else { 2 }, patch);
            t.truth(tables.len > 0);
            for word in [4, 8] {
                for table in tables {
                    if table.description.len != 0 { sample(t, table.name, table.description, word); }
                }
            }
        };
    }
}
