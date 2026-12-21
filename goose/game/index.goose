namespace game;
import dictionary;
import std;

fn values(t: Table&, row: i64, c: Column) -> Cells, bool {
    if c.many { return t.list(row, c); }
    let value = t.cells(row, c);
    return value, value.count == 1;
}

// Keep one row number per unique key, independent of any later row decoding.
root struct RowIndex {
    names:   dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    numbers: dictionary<i64, i64>         = dictionary<i64, i64> {},
    text:    u8[>..]                      = [],
}

fn build(idx: RowIndex&, table: Table&, col: Column) -> bool {
    if col.kind == Kind.Invalid || col.kind == Kind.Float { return false; }
    for row in table.count {
        let xs, ok = table.values(row, col);
        if !ok { return false; }
        for i in xs.count {
            if xs.kind == Kind.Text {
                let key, good = table.string_at(xs.integer(i));
                if !good { return false; }
                let start = idx.text.len;
                idx.text.append(key);
                if !idx.names.insert(idx.text[start..], row) { return false; }
            } else if !xs.missing(i) && !idx.numbers.insert(xs.integer(i), row) { return false; }
        }
    }
    return true;
}

fn lookup(idx: RowIndex&, key: u8[:]) -> i64 {
    let hit = idx.names.get(key);
    if hit { return hit; }
    return -1;
}

fn lookup(idx: RowIndex&, key: i64) -> i64 {
    let hit = idx.numbers.get(key);
    if hit { return hit; }
    return -1;
}

fn count(idx: RowIndex&) -> i64 { idx.names.count + idx.numbers.count }
