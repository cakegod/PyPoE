import std;
import binary;
import game from "..";
import testing from "../../../tools/vendor/goose-test/testing";

fn ints(columns: i64, data: i64[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, (data.len / columns) as u32);
    for value in data { binary::write_u32le(raw, value as! u32); }
    for i in 8 { raw.push(0xbb); }
    return raw;
}

fn test_aliases(t: Test&) {
    let v = game::layout("Value:int", 4);
    let a = ints(1, [5, 5]);
    let b = ints(1, [7]);
    let reader = game::Reader {};
    if !reader.load(game::open_dat(a, v, 4)) || !reader.alias("Score", "Value") { t.fail("alias setup"); }
    reader.ensure_index(reader.physical("Score"));
    let builds = reader.builds;
    reader.ensure_index(reader.physical("Value"));
    let matches = reader.lookup(5);
    if reader.builds != builds || matches.count != 2 || matches.at(0) == matches.at(1) ||
        matches.at(0) != reader.row(0) || matches.at(1) != reader.row(1) || matches.only().valid { t.fail("alias lookup"); }
    if !reader.load(game::open_dat(b, v, 4)) || reader.owns(matches) || reader.owns(matches.at(0)) { t.fail("alias reload"); }
    reader.ensure_index(reader.physical("Score"));
    if reader.lookup(7).only() != reader.row(0) || reader.lookup(5).count != 0 { t.fail("stale keys"); }
    t.truth(reader.lookup(7).only() == reader.row(0));
}

fn test_schema_ownership(t: Test&) {
    let cache = game::Layouts {};
    let id = cache.resolve("Label:ref|string", 4);
    if cache.resolve("Label:ref|string", 4) != id { t.fail("duplicate layout"); }
    for i in 300 {
        let fields = cache.resolve(str("Field", i, ":int"), 4);
        if fields == id { t.fail("plan collision"); }
    }
    let narrow = cache.resolve("Label:ref|string", 4);
    let wide = cache.resolve("Label:ref|string", 8);
    let changed = cache.resolve("Description:ref|string", 4);
    if narrow != id || wide == id || changed == id || cache.width(narrow) != 4 || cache.width(wide) != 8 ||
        cache.first(changed) != "Description" { t.fail("layout or width changed"); }
    t.equal(cache.width(narrow), 4);
    t.equal(cache.width(wide), 8);
    t.equal(cache.first(changed), "Description");
}

// Native row references use the physical row ordinal and generation. Neither
// a lookup nor an identified row should materialize unrelated records.
fn test_rows(t: Test&) {
    let source = ints(1, [10, 20, 30]);
    let other = ints(1, [5, 6, 7]);
    let empty = ints(1, []);
    let v = game::layout("Value:int", 4);
    let first = game::open_dat(source, v, 4);
    let next = game::open_dat(other, v, 4);
    let table = game::Reader {};
    t.truth(table.load(first));
    t.equal(table.decoded, 0);
    let scan = table.scan();
    let a = table.row(0);
    t.equal(table.step(scan), a);
    t.equal(table.decoded, 0);
    t.equal(table.read_int(a, 0), 10);
    t.equal(table.decoded, 1);
    t.truth(!table.cached(1));
    t.equal(table.step(scan), table.row(1));
    t.equal(table.step(scan), table.row(2));
    let b = table.row(-1);
    t.equal(b, table.row(2));
    t.truth(b != a);
    t.truth(!table.row(-4).valid);
    t.truth(!table.row(3).valid);
    t.equal(table.read_int(b, 0), 30);
    t.truth(!table.cached(1));
    let slice = table.slice(2, -1, -2);
    t.equal(slice.len, 2);
    t.equal(slice[0], b);
    t.equal(slice[1], a);
    t.truth(!table.cached(1));
    for mode in [false, true] {
        let values = table.values(a, mode);
        t.equal(values.len, 1);
        t.equal(values[0], 10);
        t.truth(contains(values, 10));
        t.equal(find_index(values) { it == 10 }, 0);
        var seen = 0;
        for value in values { if value == 10 { seen++; } }
        t.equal(seen, 1);
    }
    let same = game::Reader {};
    t.truth(same.load(first));
    t.equal(same.row(0), a);
    t.truth(same.row(1) != a);
    let changed = game::Reader {};
    t.truth(changed.load(next));
    t.truth(changed.row(0) != a);
    for release in [true, false] {
        t.truth(table.load(first));
        let current = table.row(0);
        let x = table.scan();
        let y = table.scan();
        t.equal(table.step(x), table.step(y));
        table.ensure_index(0);
        let match_rows = table.lookup(10);
        t.equal(match_rows.only(), current);
        t.truth(table.owns(match_rows));
        if release { table.release_rows(); }
        else { t.truth(table.load(next)); t.equal(table.read_int(table.row(0), 0), 5); }
        t.truth(!table.step(x).valid);
        t.truth(!table.step(y).valid);
        t.truth(x.stale);
        t.truth(y.stale);
        t.truth(!table.owns(match_rows));
        t.truth(!table.owns(current));
        t.truth(!table.owns(a));
    }
    t.truth(table.load(first));
    table.ensure_index(0);
    t.truth(!table.load(game::open_dat(source[..4], v, 4)));
    t.equal(table.decoded, 0);
    t.truth(!table.indexed);
    t.equal(table.table.count, 0);
    t.equal(table.table.data.len, 0);
    t.equal(table.table.width, 0);
    t.truth(table.load(game::open_dat(empty, v, 4)));
    t.truth(!table.row(0).valid);
}

fn test_indexed(t: Test&) {
    let many = ints(1, [10, 10, 20, 10, 10]);
    let raw = ints(1, [10, 20, 10]);
    let replacement = ints(1, [10, 30]);
    let v = game::layout("Value:int", 4);
    let table = game::Reader {};
    t.truth(table.load(game::open_dat(raw, v, 4)));
    table.ensure_index(0);
    let n = table.builds;
    table.ensure_index(0);
    t.equal(table.builds, n);
    table.build_index(0);
    t.equal(table.builds, n + 1);
    t.equal(table.decoded, 0);
    t.truth(table.alias("New", "Value"));
    t.truth(table.alias("Old", "New"));
    t.equal(table.physical("Old"), 0);
    t.equal(table.physical("New"), 0);
    t.equal(table.physical("Missing"), -1);
    let first = table.lookup(10);
    let second = table.lookup(20);
    t.equal(table.lookup(99).count, 0);
    t.truth(!table.contains_key(99));
    t.equal(first.count, 2);
    t.truth(!first.only().valid);
    t.equal(second.only(), table.row(1));
    t.equal(first.at(0), table.row(0));
    t.equal(first.at(1), table.row(2));
    t.truth(!table.cached(1));
    t.truth(table.load(game::open_dat(replacement, v, 4)));
    t.truth(!table.owns(second));
    table.ensure_index(0);
    t.equal(table.lookup(10).only(), table.row(0));
    t.equal(table.lookup(20).count, 0);
    t.truth(table.load(game::open_dat(many, v, 4)));
    table.ensure_index(0);
    let matches = table.lookup(10);
    t.truth(!matches.at(4).valid);
    t.equal(matches.at(-1), table.row(4));
    t.equal(table.decoded, 0);
    t.equal(table.read_int(matches.at(-1), 0), 10);
    t.equal(table.decoded, 1);
    t.truth(table.cached(4));
    let reversed = matches.slice(2, -1, -2);
    t.equal(reversed.len, 2);
    t.equal(reversed[0], table.row(3));
    t.equal(reversed[1], table.row(0));
    for index, i in [0, 1, 3, 4] { t.equal(matches.at(i), table.row(index)); }
}

fn test_edits(t: Test&) {
    let raw = ints(1, [10, 20, 30]);
    let v = game::layout("Value:int", 4);
    let table = game::Reader {};
    for pass in 2 {
        t.truth(table.load(game::open_dat(raw, v, 4)));
        let values = table.scan();
        t.equal(table.peek_int(table.step(values), 0), 10);
        t.equal(table.decoded, 0);
        table.set_int(table.row(1), 0, 123);
        t.equal(table.peek_int(table.step(values), 0), 123);
        t.equal(table.peek_int(table.step(values), 0), 30);
        for expected, i in [10, 123, 30] { t.equal(table.peek_int(table.row(i), 0), expected); }
        t.equal(table.decoded, 1);
        t.truth(table.cached(1));
        t.truth(!table.cached(0));
        t.truth(!table.cached(2));
        table.truncate(2);
        t.truth(!table.row(2).valid);
        t.equal(table.peek_int(table.row(1), 0), 123);
        table.release_rows();
    }
}

fn test_relations(t: Test&) {
    let a = ints(6, [0, 1, 0, 0, 10, 1, 1, 2, 1, 1, 20, 2, 2, 3, 3, 0xfefefefe, 30, 3]);
    let b = ints(1, [10, 20, 30]);
    let fields = game::layout("ForeignKey:int ForeignKeyOffset:int ForeignKeyMismatch:int ForeignKeyNone:int ForeignKeyCellValue:int ConstTest:int", 4);
    let target = game::layout("Value:int", 4);
    let source = game::Reader {};
    let other = game::Reader {};
    t.truth(source.load(game::open_dat(a, fields, 4)));
    t.truth(other.load(game::open_dat(b, target, 4)));
    t.truth(source.alias("Old", "New", "ForeignKey"));
    t.truth(source.alias("Owner", "ForeignKeyOffset"));
    t.equal(source.physical("Owner"), 1);
    t.equal(source.physical("Old"), 0);
    t.equal(source.peek_int(source.row(1), 0), 1);
    t.equal(source.peek_int(source.row(1), 1), 2);
    t.truth(!other.indexed);
    t.equal(other.decoded, 0);
    for c in [0, 1, 3, 4, 5] {
        source.ensure_index(c);
        for i in 3 {
            let r = source.row(i);
            let value = source.peek_int(r, c);
            t.equal(source.lookup(value).only(), r);
        }
        t.equal(source.decoded, 0);
        t.equal(other.decoded, 0);
    }
    for row in 3 {
        let r = source.row(row);
        let wanted = other.row(row);
        t.equal(source.related(r, 0, other, 0, -1), wanted);
        t.equal(source.related(r, 1, other, 1, -1), wanted);
        let nullable = source.related(r, 3, other, 0, -1);
        if row == 2 { t.truth(!nullable.valid); }
        else { t.equal(nullable, wanted); }
        t.equal(source.related(r, 4, other, 0, 0), wanted);
        t.truth(other.indexed);
        t.equal(source.peek_int(r, 5), row + 1);
        t.truth(game::enum_name("MOD_DOMAIN", row + 1).len != 0);
    }
    t.equal(game::enum_name("ATTRIBUTES", 1), "STRENGTH");
    t.equal(game::enum_label("ATTRIBUTES", 1), "str");
    t.equal(game::enum_label("CardAnimatedEffects", 3), "redeemer");
    t.equal(game::enum_label("RARITY", 2), "yellow");
    for i in 3 {
        t.truth(!source.related(source.row(2), 2, other, 0, -1).valid);
        t.truth(!source.related(source.row(0), 0, other, 0, 0).valid);
        t.truth(!source.related(source.row(0), 0, other, 1, -1).valid);
        t.truth(!other.contains_key(0));
    }
    source.ensure_index(source.physical("Owner"));
    let owner = source.lookup(2);
    t.equal(owner.only(), source.row(1));
    t.equal(source.read_int(owner.only(), 1), 2);
    t.equal(source.decoded, 1);
    t.truth(source.cached(1));
    source.ensure_index(source.physical("Old"));
    t.equal(source.lookup(1).only(), source.row(1));
    t.equal(source.lookup(999).count, 0);
    t.truth(!source.contains_key(999));
    let row = source.lookup(1).only();
    t.equal(source.related(row, source.physical("Old"), other, 0, -1), other.row(1));
    t.equal(source.peek_int(row, 0), 1);
    t.equal(source.peek_int(row, 1), 2);
}

fn test_reject_missing_and_mismatched_layouts(t: Test&) {
    let raw = ints(2, [0, 10, 1, 11, 2, 12]);
    let valid = game::layout("Id:int Value:int", 4);
    t.equal(game::open_dat(raw, valid, 4).count, 3);
    let missing = game::layout("", 4);
    let absent, schema_error = game::checked_dat(raw, missing, 4);
    t.equal(schema_error, 3000);
    t.equal(absent.width, 0);
    let longer = game::layout("a:int b:int c:int d:int e:int f:int g:int", 4);
    let wide, width_error = game::checked_dat(raw, longer, 4);
    t.equal(width_error, 3002);
    t.equal(wide.width, 0);
    let prefix = game::layout("Id:int", 4);
    let strict, prefix_error = game::checked_dat(raw, prefix, 4);
    t.equal(prefix_error, 3002);
    t.equal(strict.width, 0);
    let partial, ok = game::checked_dat(raw, prefix, 4, true);
    t.equal(ok, 0);
    t.equal(partial.width, 8);
    t.equal(partial.count, 3);
    for i in 3 {
        let id = partial.cells(i, prefix[0]);
        t.equal(id.integer(0), i);
    }
    let truncated, invalid = game::checked_dat(raw[..raw.len - 1], prefix, 4, true);
    t.equal(truncated.width, 0);
    t.not_equal(invalid, 0);
}

fn test_null_relation_order(t: Test&) {
    let raw = ints(1, [0xfefefefe, 0xffffffff, 0xfefefefe, 7]);
    let fields = game::layout("Key:uint", 4);
    let reader = game::Reader {};
    t.truth(reader.load(game::open_dat(raw, fields, 4)));
    reader.ensure_index(0);
    let raw_hits = reader.lookup(0xfefefefe);
    t.equal(raw_hits.count, 2);
    t.equal(reader.lookup(0xffffffff).only(), reader.row(1));
    reader.ensure_index(0, true);
    t.is_false(reader.owns(raw_hits));
    let missing = reader.lookup(0xffffffff);
    t.equal(missing.count, 3);
    for i in 3 { t.equal(missing.at(i), reader.row(i)); }
    t.equal(reader.lookup(0xfefefefe).count, 3);
    t.equal(reader.lookup(7).only(), reader.row(3));
    t.equal(reader.decoded, 0);
    reader.ensure_index(0);
    t.is_false(reader.owns(missing));
    t.equal(reader.lookup(0xffffffff).count, 1);
}

fn test_list_index(t: Test&) {
    let fields = game::layout("Values:ref|list|uint", 8);
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 3);
    for value in [4, 8, 0, 0, 3, 24] { binary::write_u64le(raw, value as u64); }
    raw.push_n(0xbb, 8);
    for value in [17, 0, 17, 0, 17, 42, 42] { binary::write_u32le(raw, value as u32); }
    for warm in [false, true] {
        let reader = game::Reader {};
        t.truth(reader.load(game::open_dat(raw, fields, 8)));
        if warm { for i in reader.table.count { reader.decode(reader.row(i)); } }
        reader.ensure_index(0);
        t.truth(reader.indexed);
        t.equal(reader.list_keys.len, 3);
        for key, i in [17, 0, 42] { t.equal(reader.list_keys[i], key); }
        t.truth(reader.lookup(0).only() == reader.row(0));
        t.truth(reader.lookup(42).only() == reader.row(2));
        let matches = reader.lookup(17);
        t.equal(matches.count, 2);
        t.truth(matches.at(0) == reader.row(0));
        t.truth(matches.at(1) == reader.row(2));
        t.is_false(matches.only().valid);
        let first, ok1 = reader.table.list(0, fields[0]);
        let empty, ok2 = reader.table.list(1, fields[0]);
        let last, ok3 = reader.table.list(2, fields[0]);
        t.truth(ok1 && ok2 && ok3);
        t.equal(first.count, 4);
        t.equal(empty.count, 0);
        t.equal(last.count, 3);
        for value, i in [17, 0, 17, 0] { t.equal(first.integer(i), value); }
        for value, i in [17, 42, 42] { t.equal(last.integer(i), value); }
        reader.truncate(1);
        t.is_false(reader.owns(matches));
        reader.ensure_index(0);
        t.equal(reader.list_keys.len, 2);
        t.truth(reader.lookup(17).only() == reader.row(0));
        t.is_false(reader.contains_key(42));
    }
    // A bad later row must not publish the prefix of a partially built index.
    let malformed = game::Reader {};
    raw[44] = 0xff;
    t.truth(malformed.load(game::open_dat(raw, fields, 8)));
    malformed.ensure_index(0);
    t.is_false(malformed.indexed);
    t.equal(malformed.list_keys.len, 0);
    t.equal(malformed.lookup(17).count, 0);
}

fn test_string_index(t: Test&) {
    for word in [4, 8] {
        let fields = game::layout("Kind:ubyte Id:ref|string", word);
        var raw: u8[>..] = [];
        binary::write_u32le(raw, 4);
        for offset in [8, 20, 8, 24] {
            raw.push(1);
            if word == 4 { binary::write_u32le(raw, offset as u32); }
            else { binary::write_u64le(raw, offset as u64); }
            raw.push_n(0xaa, 3);
        }
        raw.push_n(0xbb, 8);
        for unit in [67, 97, 102, 233, 0, 0, 0, 0, 67, 97, 102, 233, 0, 0] {
            binary::write_u16le(raw, unit as u16);
        }
        let table, error = game::checked_dat(raw, fields, word, true);
        let reader = game::Reader {};
        t.equal(error, 0);
        t.truth(reader.load(table));
        reader.ensure_index(1);
        t.truth(reader.indexed);
        t.equal(reader.text_keys.len, 2);
        t.equal(reader.text_keys[0], "Café");
        t.equal(reader.text_keys[1], "");
        let matches = reader.lookup("Café");
        t.equal(matches.count, 3);
        for ordinal, i in [0, 2, 3] { t.truth(matches.at(i) == reader.row(ordinal)); }
        t.truth(reader.lookup("").only() == reader.row(1));
        t.equal(reader.lookup("Cafe").count, 0);
        t.equal(reader.decoded, 0);
        reader.truncate(2);
        t.is_false(reader.owns(matches));
        reader.ensure_index(1);
        t.truth(reader.lookup("Café").only() == reader.row(0));
        reader.build_index(0);
        t.equal(reader.lookup("").count, 0);
        t.equal(reader.lookup(1).count, 2);
        // Publishing a valid prefix would turn corrupt data into false misses.
        raw[4 + (word + 4) + 1] = 0xff;
        t.truth(reader.load(table));
        reader.ensure_index(1);
        t.is_false(reader.indexed);
        t.equal(reader.text_keys.len, 0);
        t.equal(reader.lookup("Café").count, 0);
    }
}

fn test_invalid_layout_diagnostic(t: Test&) {
    for word in [4, 8] {
        let fields, error = game::checked_layout("Valid:int Level:invalid", word, "PropertyTest.dat");
        t.equal(fields.len, 0);
        t.equal(error, "PropertyTest.dat.Level: Unknown or unsupported DAT field type 'invalid'");
        let valid, good = game::checked_layout("Level:int Text:ref|string", word, "PropertyTest.dat");
        t.equal(good, "");
        t.equal(valid.len, 2);
        t.equal(valid[1].offset, 4);
        t.equal(valid[1].size, word);
    }
}

fn test_counterfactual_copy(t: Test&) {
    let fields = game::layout("Stat1Min:int Stat1Max:int Id:uint", 8);
    let raw = ints(3, [14, 18, 23]); let table = game::open_dat(raw, fields, 8);
    var copy: u8[>..] = [];
    t.truth(table.intervene(0, [game::Substitution { "Stat1Min", 14, 9 }], copy));
    let changed = game::open_dat(copy, fields, 8);
    let updated = changed.cells(0, fields[0]); let original = table.cells(0, fields[0]);
    t.equal(updated.integer(0), 9); t.equal(original.integer(0), 14);
    var bad: u8[>..] = [];
    t.is_false(table.intervene(0, [game::Substitution { "Id", 23, 0 }], bad));
    t.is_false(table.intervene(0, [game::Substitution { "Stat1Min", 15, 9 }], bad));
    t.is_false(table.intervene(1, [game::Substitution { "Stat1Min", 14, 9 }], bad));
}

fn test_passive_intervention(t: Test&) {
    let fields = game::layout("Stat1Value:int Stat1Min:int Stat8Value:int", 8);
    let raw = ints(3, [14, 18, 23]); let table = game::open_dat(raw, fields, 8);
    let edit = game::Substitution { "Stat1Value", 14, -2 };
    var copy = str("");
    t.is_false(table.intervene(0, [edit], copy));
    t.is_false(table.intervene(0, [game::Substitution { "Stat1Min", 18, 0 }], copy, true));
    t.is_false(table.intervene(0, [game::Substitution { "Stat8Value", 23, 0 }], copy, true));
    t.is_false(table.intervene(0, [edit, edit], copy, true));
    t.truth(table.intervene(0, [edit], copy, true));
    let changed = game::open_dat(copy, fields, 8); let cell = changed.cells(0, fields[0]);
    t.equal(cell.integer(0), -2); t.equal(raw[4], 14);
}
