import game from "../game";
import binary;
import os;
import std;

// Expected values are from the independent struct.pack inputs, not a Python decode.
fn check_table(name: u8[:], description: u8[:], word: i64, data: u8[:], expected: u8[:]) {
    let columns = game::layout(description, word);
    let table = game::open_dat(data, columns, word);
    if table.count != 3 { abort(name); }
    var out: u8[>..] = [];
    for row in table.count {
        for col in columns {
            var values = table.cells(row, col);
            if col.many {
                let items, ok = table.list(row, col);
                if !ok { abort(str(name, ".", col.name)); }
                values = items;
                out.push('[');
            }
            for i in values.count {
                if i > 0 { out.append(", "); }
                if values.missing(i) { out.append("None"); }
                else if values.kind == game::Kind.Text {
                    let text, ok = table.string_at(values.integer(i));
                    if !ok { abort(str(name, ".", col.name)); }
                    out.push('\''); out.append(text); out.push('\'');
                } else if values.kind == game::Kind.Flag {
                    out.append(if values.integer(i) == 1 { "True" } else { "False" });
                } else if values.kind == game::Kind.Float {
                    let value, ok = values.number(i);
                    if !ok || (value != -16843010.0 && value != 12.25) { abort(name); }
                    out.append(if value == 12.25 { "12.25" } else { "-16843010.0" });
                } else { format(out, values.integer(i)); }
            }
            if col.many { out.push(']'); }
            out.push('\t');
        }
    }
    if out != expected { abort(str(name, ": ", out, " expected ", expected)); }
}

fn main() {
    var data: u8[>..] = [];
    if !read_file(".cache/goose/layout-cases.bin", data) { abort("missing layout cases"); }
    var pos = 0;
    for patch, i in ["poe1", "", "1.0.0.1", "1.0.0.4.3", "1.0.0.5.2"] {
        let tables = game::catalog(if i == 0 { 1 } else { 2 }, patch);
        if tables.len == 0 { abort("empty catalogue"); }
        for word in [4, 8] {
            for table in tables {
                if table.description.len == 0 { continue; }
                let size = binary::u32le(data, pos) as i64;
                let length = binary::u32le(data, pos + 4) as i64;
                pos += 8;
                check_table(table.name, table.description, word, data[pos..pos + size], data[pos + size..pos + size + length]);
                pos += size + length;
            }
        }
    }
    if pos != data.len { abort("unconsumed layout cases"); }
}
