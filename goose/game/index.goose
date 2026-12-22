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

// A head and tail per owner plus one link per row. Non-contiguous DAT rows
// retain client order without a separate allocation per owner.
struct RowLinks { owners: i64 = 0, links: i32[>..] = [] }

fn init(idx: RowLinks&, owners: i64, rows: i64) {
    idx.owners = owners;
    for i in 2 * owners + rows { idx.links.push(-1); }
}

fn add(idx: RowLinks&, owner: i64, row: i64) {
    if owner < 0 || owner >= idx.owners { return; }
    let tail = idx.links[idx.owners + owner];
    if tail < 0 { idx.links[owner] = row as i32; }
    else { idx.links[2 * idx.owners + tail] = row as i32; }
    idx.links[idx.owners + owner] = row as i32;
}

fn build(idx: RowLinks&, owners: i64, t: Table&, column: u8[:]) {
    idx.init(owners, t.count);
    let col = t.column(column);
    for row in t.count {
        let ref = t.cells(row, col);
        if !ref.missing(0) { idx.add(ref.integer(0), row); }
    }
}

fn rows<F>(idx: RowLinks&, owner: i64) {
    if owner < 0 || owner >= idx.owners { return; }
    var row: i64 = idx.links[owner];
    while row >= 0 {
        F(row);
        row = idx.links[2 * idx.owners + row];
    }
}
