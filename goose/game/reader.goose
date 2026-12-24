namespace game;
import std;
import dictionary;

// Layouts own their spellings as well as the columns. A key may come from
// temporary input and a layout may still be in use when another is added.
struct Layout { start: i64, size: i64, width: i64 }
root struct Layouts {
    text:    u8[>..]                      = [],
    columns: Column[>..]                  = [],
    plans:   Layout[>..]                  = [],
    ids:     dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
}

fn resolve(cache: Layouts&, description: u8[:], word: i64) -> i64 {
    let key = str(word, ":", description);
    let known = cache.ids.get(key);
    if known { return known; }
    let id = cache.plans.len;
    let offset = cache.text.len;
    cache.text.append(key);
    cache.ids.insert(cache.text[offset..], id);
    let start = cache.columns.len;
    let fields = layout(cache.text[cache.text.len - description.len..], word);
    cache.columns.append(fields);
    var size = 0;
    for field in fields { size += field.size; }
    cache.plans.push(Layout { start, fields.len, size });
    return id;
}

fn width(cache: Layouts&, id: i64) -> i64 { cache.plans[id].width }
fn first(cache: Layouts&, id: i64) -> const u8[:] { cache.columns[cache.plans[id].start].name }

fn enum_field(kind: u8[:], value: i64, index: i64, game_id: i64) -> const u8[:] {
    let prefix = str(game_id, "\t", kind, "\t", value, "\t");
    for line in split(embed_file("../data/enums.tsv"), '\n') {
        if starts_with(line, prefix) { return split(line, '\t')[index]; }
    }
    return "";
}
fn enum_name(kind: u8[:], value: i64, game_id: i64 = 1) -> const u8[:] { enum_field(kind, value, 3, game_id) }
fn enum_label(kind: u8[:], value: i64, game_id: i64 = 1) -> const u8[:] { enum_field(kind, value, 4, game_id) }

// Row handles retain the source and epoch, not a decoded object. Replacement
// and cache release invalidate even a cursor over the very same byte slice.
struct Row { source: const u8[:] = "", epoch: i64 = -1, index: i64 = -1, valid: bool = false }
struct Scan { epoch: i64, next: i64, stale: bool }
struct Bucket { start: i64, count: i64 }
root struct Reader {
    table:       Table                                = default<Table>(),
    epoch:       i64                                  = 0,
    aliases:     dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    names:       u8[>..]                              = [],
    decoded:     i64                                  = 0,
    offsets:     dictionary<i64, i64>                 = dictionary<i64, i64> {},
    numbers:     i64[>..<]                            = [],
    relation:    bool                                 = false,
    indexed:     bool                                 = false,
    builds:      i64                                  = 0,
    column:      i64                                  = -1,
    buckets:     dictionary<i64, Bucket>              = dictionary<i64, Bucket> {},
    ordinals:    u32[>..<]                            = [],
    list_keys:   i64[>..<]                            = [],
    text_ids:    dictionary<const u8[:], i64>         = dictionary<const u8[:], i64> {},
    text_keys:   const u8[:][>..<]                    = [],
    text_store:  u8[>..]                              = [],
    text_used:   i64                                  = 0,
    text_groups: Bucket[>..<]                         = [],
}

fn clear_text_index(reader: Reader&) {
    reader.text_ids.clear();
    reader.text_keys.resize(0);
    // Reuse the arena up to its high-water mark without invalidating stable views.
    reader.text_used = 0;
    reader.text_groups.resize(0);
}
fn release_rows(reader: Reader&) {
    reader.epoch++;
    reader.decoded = 0;
    reader.offsets.clear();
    reader.numbers.resize(0);
    reader.indexed = false;
    reader.buckets.clear();
    reader.ordinals.resize(0);
    reader.list_keys.resize(0);
    reader.clear_text_index();
}

fn load(reader: Reader&, table: Table) -> bool {
    reader.release_rows();
    if table.width == 0 { reader.table = default<Table>(); return false; }
    reader.table = table;
    return true;
}

fn alias(reader: Reader&, name: u8[:], original: u8[:]) -> bool {
    let column = reader.physical(original);
    if column < 0 || reader.physical(name) >= 0 { return false; }
    let start = reader.names.len;
    reader.names.append(name);
    let end = reader.names.len;
    reader.names.append(reader.table.columns[column].name);
    return reader.aliases.insert(reader.names[start..end], reader.names[end..]);
}
fn alias(reader: Reader&, first: u8[:], second: u8[:], original: u8[:]) -> bool {
    return reader.alias(second, original) && reader.alias(first, second);
}
fn physical(reader: Reader&, name: u8[:]) -> i64 {
    let alias = reader.aliases.get(name);
    let key = if alias { alias[..] } else { name };
    for column, i in reader.table.columns { if column.name == key { return i; } }
    return -1;
}

fn row(reader: Reader&, index: i64) -> Row {
    let i = if index < 0 { reader.table.count + index } else { index };
    if i < 0 || i >= reader.table.count { return Row {}; }
    return Row { reader.table.data, reader.epoch, i, true };
}
fn owns(reader: Reader&, handle: Row) -> bool {
    return handle.valid && handle.epoch == reader.epoch && handle.index < reader.table.count
        && reader.table.data.len > 0 && handle.source[0] .== reader.table.data[0];
}
fn scan(reader: Reader&) -> Scan { Scan { reader.epoch, 0, false } }
fn step(reader: Reader&, cursor: Scan&) -> Row {
    if reader.epoch != cursor.epoch { cursor.stale = true; return Row {}; }
    let hit = reader.row(cursor.next);
    if hit.valid { cursor.next++; }
    return hit;
}

fn cached(reader: Reader&, index: i64) -> bool { reader.offsets.contains(index) }
fn peek_int(reader: Reader&, handle: Row, column: i64) -> i64 {
    if !reader.owns(handle) || column < 0 || column >= reader.table.columns.len { return -1; }
    let offset = reader.offsets.get(handle.index);
    if offset { return reader.numbers[offset + column]; }
    let cell = reader.table.cells(handle.index, reader.table.columns[column]);
    return cell.integer(0);
}
fn decode(reader: Reader&, handle: Row) -> i64 {
    if !reader.owns(handle) { return -1; }
    let known = reader.offsets.get(handle.index);
    if known { return known; }
    let start = reader.numbers.len;
    for field in reader.table.columns {
        let cell = reader.table.cells(handle.index, field);
        reader.numbers.push(cell.integer(0));
    }
    reader.offsets.insert(handle.index, start);
    reader.decoded++;
    return start;
}
fn read_int(reader: Reader&, handle: Row, column: i64) -> i64 {
    if column < 0 || column >= reader.table.columns.len { return -1; }
    let offset = reader.decode(handle);
    if offset < 0 { return -1; }
    return reader.numbers[offset + column];
}
fn set_int(reader: Reader&, handle: Row, column: i64, value: i64) {
    if column < 0 || column >= reader.table.columns.len { return; }
    let offset = reader.decode(handle);
    if offset < 0 { return; }
    reader.numbers[offset + column] = value;
    if reader.column == column { reader.indexed = false; }
}
fn truncate(reader: Reader&, count: i64) {
    if count < 0 || count >= reader.table.count { return; }
    reader.table.count = count;
    reader.indexed = false;
}
fn values(reader: Reader&, handle: Row, projected: bool) -> i64[>..] {
    var values: i64[>..] = [];
    for c in reader.table.columns.len {
        values.push(if projected { reader.peek_int(handle, c) } else { reader.read_int(handle, c) });
    }
    return values;
}

struct Matches { reader: Reader&, epoch: i64, build: i64, start: i64, count: i64 }
fn owns(reader: Reader&, hits: Matches) -> bool {
    return hits.reader .== reader && hits.epoch == reader.epoch && hits.build == reader.builds && reader.indexed;
}
fn at(hits: Matches, index: i64) -> Row {
    let i = if index < 0 { hits.count + index } else { index };
    if i < 0 || i >= hits.count || !hits.reader.owns(hits) { return Row {}; }
    return hits.reader.row(hits.reader.ordinals[hits.start + i]);
}
fn only(hits: Matches) -> Row { if hits.count == 1 { hits.at(0) } else { Row {} } }
fn at(reader: Reader&, index: i64) -> Row { reader.row(index) }
fn slice(items, start: i64, stop: i64, step: i64) -> Row[>..] {
    var rows: Row[>..] = [];
    if step == 0 { return rows; }
    var i = start;
    while (step > 0 && i < stop) || (step < 0 && i > stop) {
        let handle = items.at(i);
        if !handle.valid { break; }
        rows.push(handle);
        i += step;
    }
    return rows;
}

// Two passes give a packed list of row ordinals with no per-key allocations.
// Inserting in reverse preserves original table order within duplicate keys.
// Relation indexes share one bucket for all DAT null encodings. Raw
// indexes retain the exact stored values, even on the same column.
fn index_key(reader: Reader&, key: i64) -> i64 {
    if reader.relation && missing_integer(reader.table.columns[reader.column].kind, key) { return 0xfefefefe; }
    return key;
}
// A list row can repeat a key. Count each (key, row) pair once, then fill
// packed buckets in row order without allocating a set for every list.
fn build_list_index(reader: Reader&, field: Column) {
    for row in reader.table.count {
        let values, ok = reader.table.list(row, field);
        if !ok {
            reader.list_keys.resize(0);
            reader.buckets.clear();
            reader.ordinals.resize(0);
            return;
        }
        for i in values.count {
            let key = reader.index_key(values.integer(i));
            reader.buckets.update(key, Bucket { -1, 0 }) { b =>
                if b.count == 0 { reader.list_keys.push(key); }
                if b.start != row { b.start = row; b.count++; }
            };
        }
    }
    var end = 0;
    for key in reader.list_keys {
        let b = reader.buckets.get(key);
        guard b else { abort("missing list index entry"); }
        b.start = end;
        end += b.count;
        b.count = 0;
    }
    reader.ordinals.resize(end, 0);
    for row in reader.table.count {
        let values, ok = reader.table.list(row, field);
        for i in values.count {
            let b = reader.buckets.get(reader.index_key(values.integer(i)));
            guard b else { abort("missing list index entry"); }
            let at = b.start + b.count;
            if b.count > 0 && reader.ordinals[at - 1] == row { continue; }
            reader.ordinals[at] = row as u32;
            b.count++;
        }
    }
    reader.indexed = true;
}

// Decode each distinct physical offset once; equal text from different offsets
// belongs to one bucket. Keep the keys in first-row order, not hash order.
fn build_text_index(reader: Reader&, column: i64) {
    var offsets = dictionary<i64, i64> {};
    for row in reader.table.count {
        let off = reader.peek_int(reader.row(row), column);
        let known = offsets.get(off);
        if known { reader.text_groups[known].count++; continue; }
        let text, ok = reader.table.string_at(off);
        if !ok { reader.clear_text_index(); reader.ordinals.resize(0); return; }
        let same = reader.text_ids.get(text);
        var id = reader.text_keys.len;
        if same { id = same; }
        else {
            let start = reader.text_used;
            reader.text_used += text.len;
            if reader.text_store.len < reader.text_used { reader.text_store.push_n(0, reader.text_used - reader.text_store.len); }
            for byte, i in text { reader.text_store[start + i] = byte; }
            let key = reader.text_store[start..reader.text_used];
            reader.text_keys.push(key);
            reader.text_ids.insert(key, id);
            reader.text_groups.push(Bucket { 0, 0 });
        }
        offsets.insert(off, id);
        reader.text_groups[id].count++;
    }
    var end = 0;
    for &group in reader.text_groups { end += group.count; group.start = end; }
    reader.ordinals.resize(reader.table.count, 0);
    for i in reader.table.count {
        let row = reader.table.count - 1 - i;
        let id = offsets.get(reader.peek_int(reader.row(row), column));
        guard id else { abort("missing text index entry"); }
        let group = &reader.text_groups[id];
        group.start--;
        reader.ordinals[group.start] = row as u32;
    }
    reader.indexed = true;
}

fn build_index(reader: Reader&, column: i64, relation: bool = false) {
    reader.buckets.clear();
    reader.list_keys.resize(0);
    reader.clear_text_index();
    reader.indexed = false;
    if column < 0 || column >= reader.table.columns.len { return; }
    reader.column = column;
    reader.relation = relation;
    reader.builds++;
    if reader.table.columns[column].many {
        reader.build_list_index(reader.table.columns[column]);
        return;
    }
    if reader.table.columns[column].kind == Kind.Text { reader.build_text_index(column); return; }
    reader.ordinals.resize(reader.table.count, 0);
    reader.buckets.reserve(reader.table.count);
    for i in reader.table.count {
        let key = reader.index_key(reader.peek_int(reader.row(i), column));
        reader.buckets.update(key, Bucket { 0, 0 }) { b => b.count++; };
    }
    var end = 0;
    reader.buckets.each() { key, bucket =>
        end += bucket.count;
        bucket.start = end;
    };
    for i in reader.table.count {
        let ordinal = reader.table.count - 1 - i;
        let key = reader.index_key(reader.peek_int(reader.row(ordinal), column));
        let b = reader.buckets.get(key);
        guard b else { abort("missing index entry"); }
        b.start--;
        reader.ordinals[b.start] = ordinal as u32;
    }
    reader.indexed = true;
}
fn ensure_index(reader: Reader&, column: i64, relation: bool = false) {
    if !reader.indexed || reader.column != column || reader.relation != relation { reader.build_index(column, relation); }
}
fn lookup(reader: Reader&, key: u8[:]) -> Matches {
    let id = reader.text_ids.get(key);
    if reader.indexed && id {
        let group = reader.text_groups[id];
        return Matches { reader, reader.epoch, reader.builds, group.start, group.count };
    }
    return Matches { reader, reader.epoch, reader.builds, 0, 0 };
}
fn lookup(reader: Reader&, key: i64) -> Matches {
    let hit = reader.buckets.get(if reader.indexed { reader.index_key(key) } else { key });
    if hit && reader.indexed { return Matches { reader, reader.epoch, reader.builds, hit.start, hit.count }; }
    return Matches { reader, reader.epoch, reader.builds, 0, 0 };
}
fn contains_key(reader: Reader&, key: i64) -> bool { reader.indexed && reader.buckets.contains(reader.index_key(key)) }
fn related(source: Reader&, handle: Row, field: i64, target: Reader&, offset: i64, column: i64) -> Row {
    let key = source.peek_int(handle, field);
    if field < 0 || field >= source.table.columns.len || key < offset || missing_integer(source.table.columns[field].kind, key) { return Row {}; }
    if column < 0 { return target.row(key - offset); }
    target.ensure_index(column);
    return target.lookup(key - offset).only();
}
