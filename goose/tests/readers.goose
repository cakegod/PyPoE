import std;
import binary;
import game from "../game";

fn ints(columns: i64, data: i64[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, (data.len / columns) as u32);
    for value in data { binary::write_u32le(raw, value as! u32); }
    for i in 8 { raw.push(0xbb); }
    return raw;
}

// Native row references use the physical row ordinal and generation. Neither
// a lookup nor an identified row should materialize unrelated records.
fn rows() {
    let source = ints(1, [10, 20, 30]);
    let other = ints(1, [5, 6, 7]);
    let empty = ints(1, []);
    let v = game::layout("Value:int", 4);
    let first = game::open_dat(source, v, 4);
    let next = game::open_dat(other, v, 4);
    let table = game::Reader {};
    if !table.load(first) || table.decoded != 0 { abort("eager table load"); }
    let scan = table.scan();
    let a = table.row(0);
    if table.step(scan) != a || table.decoded != 0 { abort("borrowed scan"); }
    if table.read_int(a, 0) != 10 || table.decoded != 1 || table.cached(1) { abort("sparse read"); }
    if table.step(scan) != table.row(1) || table.step(scan) != table.row(2) { abort("partial scan"); }
    let b = table.row(-1);
    if b != table.row(2) || b == a || table.row(-4).valid || table.row(3).valid { abort("row identity"); }
    if table.read_int(b, 0) != 30 || table.cached(1) { abort("trailing row"); }
    let slice = table.slice(2, -1, -2);
    if slice.len != 2 || slice[0] != b || slice[1] != a || table.cached(1) { abort("reverse slice"); }
    for mode in [false, true] {
        let values = table.values(a, mode);
        if values.len != 1 || values[0] != 10 || !contains(values, 10) || (find_index(values) { it == 10 }) != 0 { abort("row sequence"); }
        var seen = 0;
        for value in values { if value == 10 { seen++; } }
        if seen != 1 { abort("row count"); }
    }
    let same = game::Reader {};
    if !same.load(first) || same.row(0) != a || same.row(1) == a { abort("stable identity"); }
    let changed = game::Reader {};
    if !changed.load(next) || changed.row(0) == a { abort("cross-table identity"); }
    for release in [true, false] {
        if !table.load(first) { abort("reload"); }
        let current = table.row(0);
        let x = table.scan();
        let y = table.scan();
        if table.step(x) != table.step(y) { abort("first cursor"); }
        table.ensure_index(0);
        let match_rows = table.lookup(10);
        if match_rows.only() != current || !table.owns(match_rows) { abort("unique result"); }
        if release { table.release_rows(); }
        else { if !table.load(next) || table.read_int(table.row(0), 0) != 5 { abort("replacement"); } }
        if table.step(x).valid || table.step(y).valid || !x.stale || !y.stale { abort("expired scan"); }
        if table.owns(match_rows) || table.owns(current) || table.owns(a) { abort("stale index or cell"); }
    }
    if !table.load(first) { abort("reload"); }
    table.ensure_index(0);
    if table.load(game::open_dat(source[..4], v, 4)) || table.decoded != 0 || table.indexed || table.table.count != 0
        || table.table.data.len != 0 || table.table.width != 0 { abort("bad load retained state"); }
    if !table.load(game::open_dat(empty, v, 4)) || table.row(0).valid { abort("empty reload"); }
}

fn indexed() {
    let many = ints(1, [10, 10, 20, 10, 10]);
    let raw = ints(1, [10, 20, 10]);
    let replacement = ints(1, [10, 30]);
    let v = game::layout("Value:int", 4);
    let table = game::Reader {};
    if !table.load(game::open_dat(raw, v, 4)) { abort("index load"); }
    table.ensure_index(0);
    let n = table.builds;
    table.ensure_index(0);
    if table.builds != n { abort("repeated indexing"); }
    table.build_index(0);
    if table.builds != n + 1 || table.decoded != 0 { abort("forced rebuild"); }
    if !table.alias("New", "Value") || !table.alias("Old", "New") { abort("alias chain"); }
    if table.physical("Old") != 0 || table.physical("New") != 0 || table.physical("Missing") != -1 { abort("physical lookup"); }
    let first = table.lookup(10);
    let second = table.lookup(20);
    if table.lookup(99).count != 0 || table.contains_key(99) || first.count != 2 || first.only().valid || second.only() != table.row(1) { abort("index cardinality"); }
    if first.at(0) != table.row(0) || first.at(1) != table.row(2) || table.cached(1) { abort("duplicate order"); }
    if !table.load(game::open_dat(replacement, v, 4)) || table.owns(second) { abort("stale lookup"); }
    table.ensure_index(0);
    if table.lookup(10).only() != table.row(0) || table.lookup(20).count != 0 { abort("replacement keys"); }
    if !table.load(game::open_dat(many, v, 4)) { abort("larger duplicate set"); }
    table.ensure_index(0);
    let matches = table.lookup(10);
    if matches.at(4).valid || matches.at(-1) != table.row(4) || table.decoded != 0 { abort("sparse match"); }
    if table.read_int(matches.at(-1), 0) != 10 || table.decoded != 1 || !table.cached(4) { abort("negative subscript"); }
    let reversed = matches.slice(2, -1, -2);
    if reversed.len != 2 || reversed[0] != table.row(3) || reversed[1] != table.row(0) { abort("match slice"); }
    for index, i in [0, 1, 3, 4] { if matches.at(i) != table.row(index) { abort("match order"); } }
}

fn edits() {
    let raw = ints(1, [10, 20, 30]);
    let v = game::layout("Value:int", 4);
    let table = game::Reader {};
    for pass in 2 {
        if !table.load(game::open_dat(raw, v, 4)) { abort("read rows"); }
        let values = table.scan();
        if table.peek_int(table.step(values), 0) != 10 || table.decoded != 0 { abort("stream projection"); }
        table.set_int(table.row(1), 0, 123);
        if table.peek_int(table.step(values), 0) != 123 || table.peek_int(table.step(values), 0) != 30 { abort("edits during iteration"); }
        for expected, i in [10, 123, 30] { if table.peek_int(table.row(i), 0) != expected { abort("edited scan"); } }
        if table.decoded != 1 || !table.cached(1) || table.cached(0) || table.cached(2) { abort("edit footprint"); }
        table.truncate(2);
        if table.row(2).valid || table.peek_int(table.row(1), 0) != 123 { abort("truncate"); }
        table.release_rows();
    }
}

fn relations() {
    let a = ints(6, [0, 1, 0, 0, 10, 1, 1, 2, 1, 1, 20, 2, 2, 3, 3, 0xfefefefe, 30, 3]);
    let b = ints(1, [10, 20, 30]);
    let fields = game::layout("ForeignKey:int ForeignKeyOffset:int ForeignKeyMismatch:int ForeignKeyNone:int ForeignKeyCellValue:int ConstTest:int", 4);
    let target = game::layout("Value:int", 4);
    let source = game::Reader {};
    let other = game::Reader {};
    if !source.load(game::open_dat(a, fields, 4)) || !other.load(game::open_dat(b, target, 4)) { abort("relation layout"); }
    if !source.alias("Old", "New", "ForeignKey") || !source.alias("Owner", "ForeignKeyOffset") { abort("relation aliases"); }
    if source.physical("Owner") != 1 || source.physical("Old") != 0 { abort("alias identity"); }
    if source.peek_int(source.row(1), 0) != 1 || source.peek_int(source.row(1), 1) != 2 || other.indexed || other.decoded != 0 { abort("unused relation"); }
    for c in [0, 1, 3, 4, 5] {
        source.ensure_index(c);
        for i in 3 {
            let r = source.row(i);
            let value = source.peek_int(r, c);
            if source.lookup(value).only() != r { abort(fields[c].name); }
        }
        if source.decoded != 0 || other.decoded != 0 { abort("materialized a relation key"); }
    }
    for row in 3 {
        let r = source.row(row);
        let wanted = other.row(row);
        if source.related(r, 0, other, 0, -1) != wanted || source.related(r, 1, other, 1, -1) != wanted { abort("row relation"); }
        let nullable = source.related(r, 3, other, 0, -1);
        if row == 2 { if nullable.valid { abort("null link"); } }
        else if nullable != wanted { abort("nullable relation"); }
        if source.related(r, 4, other, 0, 0) != wanted || !other.indexed { abort("lookup relation"); }
        if source.peek_int(r, 5) != row + 1 || game::enum_name("MOD_DOMAIN", row + 1).len == 0 { abort("domain"); }
    }
    if game::enum_name("ATTRIBUTES", 1) != "STRENGTH" || game::enum_label("ATTRIBUTES", 1) != "str"
        || game::enum_label("CardAnimatedEffects", 3) != "redeemer" || game::enum_label("RARITY", 2) != "yellow" { abort("named enums"); }
    for i in 3 {
        if source.related(source.row(2), 2, other, 0, -1).valid || source.related(source.row(0), 0, other, 0, 0).valid ||
            source.related(source.row(0), 0, other, 1, -1).valid || other.contains_key(0) { abort("missing relation"); }
    }
    source.ensure_index(source.physical("Owner"));
    let owner = source.lookup(2);
    if owner.only() != source.row(1) || source.read_int(owner.only(), 1) != 2 || source.decoded != 1 || !source.cached(1) { abort("lazy matching row"); }
    source.ensure_index(source.physical("Old"));
    if source.lookup(1).only() != source.row(1) || source.lookup(999).count != 0 || source.contains_key(999) { abort("renamed index"); }
    let row = source.lookup(1).only();
    if source.related(row, source.physical("Old"), other, 0, -1) != other.row(1) || source.peek_int(row, 0) != 1 || source.peek_int(row, 1) != 2 { abort("resolve only requested key"); }
}

fn main() {
    aliases();
    schema_ownership();
    rows();
    indexed();
    edits();
    relations();
}

fn aliases() {
    let v = game::layout("Value:int", 4);
    let a = ints(1, [5, 5]);
    let b = ints(1, [7]);
    let reader = game::Reader {};
    if !reader.load(game::open_dat(a, v, 4)) || !reader.alias("Score", "Value") { abort("alias setup"); }
    reader.ensure_index(reader.physical("Score"));
    let builds = reader.builds;
    reader.ensure_index(reader.physical("Value"));
    let matches = reader.lookup(5);
    if reader.builds != builds || matches.count != 2 || matches.at(0) == matches.at(1) ||
        matches.at(0) != reader.row(0) || matches.at(1) != reader.row(1) || matches.only().valid { abort("alias lookup"); }
    if !reader.load(game::open_dat(b, v, 4)) || reader.owns(matches) || reader.owns(matches.at(0)) { abort("alias reload"); }
    reader.ensure_index(reader.physical("Score"));
    if reader.lookup(7).only() != reader.row(0) || reader.lookup(5).count != 0 { abort("stale keys"); }
}

fn schema_ownership() {
    let cache = game::Layouts {};
    let id = cache.resolve("Label:ref|string", 4);
    if cache.resolve("Label:ref|string", 4) != id { abort("duplicate layout"); }
    for i in 300 {
        let fields = cache.resolve(str("Field", i, ":int"), 4);
        if fields == id { abort("plan collision"); }
    }
    let narrow = cache.resolve("Label:ref|string", 4);
    let wide = cache.resolve("Label:ref|string", 8);
    let changed = cache.resolve("Description:ref|string", 4);
    if narrow != id || wide == id || changed == id || cache.width(narrow) != 4 || cache.width(wide) != 8 ||
        cache.first(changed) != "Description" { abort("layout or width changed"); }
}
