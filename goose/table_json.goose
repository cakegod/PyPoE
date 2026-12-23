import std;
import os;
import json;
import math;
import binary;

extern fn emit(data: const u8[:]) -> i32;
extern fn decimal(value: f64, buffer: u8[:]) -> i64;

fn output(data: u8[:]) {
    if emit(data) == 0 { fail("Could not write JSON output."); }
}

fn legacy_stdout() -> bool {
    var encoding: u8[>..] = [];
    if !env("PYTHONIOENCODING", encoding) { return false; }
    let codec, errors, more = split_once(encoding, ':');
    let key = folded(codec, 2);
    return key.len > 0 && key != "utf8" && key != "utf8sig";
}

fn ascii_json(result: u8[>..]&, text: u8[:]) {
    fn unit(code: i64) {
        result.append("\\u");
        for i in 4 { result.push("0123456789abcdef"[(code >> (12 - 4 * i)) & 15]); }
    }
    each_utf8(text) { c =>
        if c < 127 { result.push(c as u8); }
        else if c < 65536 { unit(c); }
        else { unit(0xd800 + ((c - 65536) >> 10)); unit(0xdc00 + ((c - 65536) & 1023)); }
    };
}

fn escaped(text: u8[:], ascii_only: bool) {
    if !ascii_only { output(text); return; }
    var result: u8[>..] = [];
    ascii_json(result, text);
    output(result);
}

fn json_value(out: u8[>..]&, t: game::Table&, cells: game::Cells, pos: i64, label: u8[:], row: i64, name: u8[:]) {
    if cells.kind == game::Kind.Text {
        let text, ok = t.string_at(cells.integer(pos));
        if !ok { fail(str("Cannot decode ", label, ": invalid string at row ", row, ", column ", name)); }
        json::format_string(out, text);
    } else if pos >= cells.count { out.append("null"); }
    else if cells.kind == game::Kind.Float {
        let number, ok = cells.number(pos);
        if !ok || !is_finite(number) { fail(str(label, ": row ", row, ", column ", name, " contains a non-finite number. JSON cannot represent NaN or infinity. Use --format parquet -o DIR to preserve these values.")); }
        var buffer: u8[64] = [0; 64];
        let n = decimal(number, buffer);
        if n == 0 { fail("Cannot format DAT number."); }
        out.append(buffer[..n]);
        if !contains(buffer[..n], '.') && !contains(buffer[..n], 'e') { out.append(".0"); }
    } else {
        let value = cells.integer(pos);
        if cells.size >= 4 && game::missing_integer(cells.kind, value) { out.append("null"); }
        else if cells.kind == game::Kind.Flag { json::format_bool(out, value != 0); }
        else if value >= 0 && value <= 9 { out.push('0' + (value as u8)); }
        else if cells.kind == game::Kind.Ref || cells.kind == game::Kind.Unsigned { format(out, value as! u64); }
        else { format(out, value); }
    }
}

fn write_json(t: game::Table&, spec: game::TableSpec&, opts: TableOptions&, first: bool) {
    let raw = storage::headers(spec.header);
    let headers = split(raw, 0);
    let offset = (if opts.compact { 0 } else { 4 }) + (if opts.objects { 2 } else { 0 });
    write_json_table(t, spec.name, headers[offset], headers[offset + 1], if t.count == 0 { 0 } else { t.width }, opts, first);
}

fn write_json_table(t: game::Table&, name: u8[:], header: u8[:], virtual_header: u8[:], record_length: i64, opts: TableOptions&, first: bool) {
    let line = if opts.compact { "" } else { "\n    " };
    let indent = if opts.compact { "" } else { "\n        " };
    let colon = if opts.compact { ":" } else { ": " };
    output(str(if first { "[" } else { "," }, line, "{", indent, "\"filename\"", colon, "\"", name, "\",", indent, "\"header\"", colon));
    escaped(header, opts.ascii_only);
    output(str(",", indent, "\"data\"", colon, "["));
    // Each column has the same separator, indentation and optional key in every row.
    let row_indent = if opts.compact { "" } else { "\n            " };
    let field_indent = if opts.compact { "" } else { "\n                " };
    let element = if opts.compact { "," } else { ",\n                    " };
    var keys: u8[>..] = [];
    var prefixes: u8[:][>..] = [];
    if t.count > 0 {
        for c, i in t.columns {
            let start = keys.len;
            if i > 0 { keys.push(','); }
            keys.append(field_indent);
            if opts.objects { json::format_string(keys, c.name); keys.append(colon); }
            prefixes.push(keys[start..]);
        }
    }
    // Numbers, booleans, nulls and punctuation are already ASCII.
    let escape_rows = opts.ascii_only && any(t.columns) { c =>
        c.kind == game::Kind.Text || (opts.objects && any(c.name) { it >= 0x7f })
    };
    for row in t.count {
        var out: u8[>..] = [];
        if row > 0 { out.push(','); }
        out.append(row_indent);
        out.push(if opts.objects { '{' } else { '[' });
        for c, i in t.columns {
            out.append(prefixes[i]);
            if c.many {
                let xs, ok = t.list(row, c);
                if !ok { fail(str("Cannot decode ", name, ": invalid list at row ", row, ", column ", c.name)); }
                out.push('[');
                for j in xs.count {
                    out.append(element[if j == 0 { 1 } else { 0 }..]);
                    json_value(out, t, xs, j, name, row, c.name);
                }
                if xs.count > 0 { out.append(field_indent); }
                out.push(']');
            } else { json_value(out, t, t.cells(row, c), 0, name, row, c.name); }
        }
        out.append(row_indent);
        out.push(if opts.objects { '}' } else { ']' });
        escaped(out, escape_rows);
    }
    if t.count > 0 { output(indent); }
    output("]");
    if opts.virtual { output(str(",", indent, "\"virtual_header\"", colon)); escaped(virtual_header, opts.ascii_only); }
    if opts.lengths { output(str(",", indent, "\"record_length\"", colon, record_length)); }
    output(str(line, "}"));
}
