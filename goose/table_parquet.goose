import std;

extern fn arrow_event(op: const u8[:], column: i64, data: const u8[:], value: i64, number: f64) -> i32;

fn arrow(op: u8[:], column: i64 = 0, data: u8[:] = "", value: i64 = 0, number: f64 = 0.0) {
    let status = arrow_event(op, column, data, value, number);
    if status < 0 { fail("Parquet export needs pypoe-parquet.so. Install the parquet extra and run bash tools/ci/goose-parquet.sh."); }
    if status == 0 { fail("Could not write Parquet data."); }
}

fn write_parquet(t: game::Table&, name: u8[:]) {
    var schema: u8[>..] = [];
    for c in t.columns {
        if c.name == "_rowid" { fail("_rowid is reserved in Parquet exports."); }
        format(schema, c.name, ":", c.kind, "\n");
    }
    arrow(str(name[..name.len - 4], ".parquet"), -1, schema, t.word);
    for row in t.count {
        arrow("row");
        for c, i in t.columns {
            var cells = t.cells(row, c);
            if starts_with(c.kind, "ref|list|") {
                let xs, ok = t.list(row, c);
                if !ok { fail(str(name, ": invalid list at row ", row, ", column ", c.name)); }
                cells = xs;
                arrow("list", i);
            }
            for j in cells.count {
                if cells.kind == "ref|string" {
                    let text, ok = t.string_at(cells.integer(j));
                    if !ok { fail(str(name, ": invalid string at row ", row, ", column ", c.name)); }
                    arrow("value", i, text);
                } else if cells.missing(j) { arrow("null", i); }
                else if cells.kind == "float" {
                    let number, ok = cells.number(j);
                    if !ok { fail("Invalid float."); }
                    arrow("value", i, "", 0, number);
                } else { arrow("value", i, "", cells.integer(j)); }
            }
        }
    }
    arrow("close");
}
