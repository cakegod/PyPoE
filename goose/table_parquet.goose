import std;

extern fn arrow_event(op: const u8[:], column: i64, data: const u8[:], value: i64, number: f64) -> i32;

fn arrow(op: u8[:], column: i64 = 0, data: u8[:] = "", value: i64 = 0, number: f64 = 0.0) {
    let status = arrow_event(op, column, data, value, number);
    if status < 0 { fail("Parquet export needs pypoe-parquet.so. Install the parquet extra and run bash tools/ci/goose-parquet.sh."); }
    if status == 0 { fail("Could not write Parquet data."); }
}

extern fn arrow_integers(column: i64, values: const i64[:], valid: const u8[:]) -> i32;

fn write_parquet(t: game::Table&, name: u8[:]) {
    var schema: u8[>..] = [];
    for c in t.columns {
        if c.name == "_rowid" { fail("_rowid is reserved in Parquet exports."); }
        format(schema, c.name, ":", c.encoding, "\n");
    }
    arrow(str(name[..name.len - 4], ".parquet"), -1, schema, t.word);
    // Fill each scalar integer column in one call per Arrow row group.
    var start = 0;
    while start < t.count {
        let count = min(16384, t.count - start);
        for n in count { arrow("row"); }
        for c, i in t.columns {
            if !c.many && c.kind != game::Kind.Text && c.kind != game::Kind.Float {
                var values: i64[>..] = [];
                var valid:  u8[>..]  = [];
                for n in count {
                    let cell = t.cells(start + n, c);
                    values.push(cell.integer(0));
                    valid.push(if cell.missing(0) { 0 } else { 1 });
                }
                if arrow_integers(i, values, valid) != 1 { fail("Could not write Parquet integer column."); }
                continue;
            }
            for n in count {
                let row = start + n;
                var cells = t.cells(row, c);
                if c.many {
                    let xs, ok = t.list(row, c);
                    if !ok { fail(str("Cannot decode ", name, ": invalid list at row ", row, ", column ", c.name)); }
                    cells = xs;
                    arrow("list", i);
                }
                for j in cells.count {
                    if cells.kind == game::Kind.Text {
                        let text, ok = t.string_at(cells.integer(j));
                        if !ok { fail(str("Cannot decode ", name, ": invalid string at row ", row, ", column ", c.name)); }
                        arrow("value", i, text);
                    } else if cells.missing(j) { arrow("null", i); }
                    else if cells.kind == game::Kind.Float {
                        let number, ok = cells.number(j);
                        if !ok { fail("Invalid float."); }
                        arrow("value", i, "", 0, number);
                    } else { arrow("value", i, "", cells.integer(j)); }
                }
            }
        }
        start += count;
    }
    arrow("close");
}
