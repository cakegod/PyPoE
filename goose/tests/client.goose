import game from "../game";
import storage from "../storage";
import os;
import std;
import json;
import binary;

fn check_keys(t: game::Table&, col: game::Column, name: u8[:]) {
    var keys = game::RowIndex {};
    if !keys.build(t, col) { abort(str(name, ".", col.name, " duplicate or unreadable key")); }
    var expected = 0;
    for row in t.count {
        let values, ok = t.values(row, col);
        if !ok { abort(name); }
        for i in values.count {
            if values.missing(i) { continue; }
            expected++;
            if col.kind == game::Kind.Text {
                let key, good = t.string_at(values.integer(i));
                if !good || keys.lookup(key) != row { abort(str(name, ".", col.name, " invalid string index")); }
            } else if keys.lookup(values.integer(i)) != row { abort(str(name, ".", col.name, " invalid numeric index")); }
        }
    }
    if expected != keys.count() { abort(str(name, ".", col.name, " unexpected index entries")); }
}

fn check_table(t: game::Table&, spec: game::TableSpec&) -> i64 {
    let name = spec.name;
    if t.width == 0 || t.columns.len == 0 || binary::u32le(t.data, 0) != t.count || t.count * t.width != t.base - 4 { abort(name); }
    for row in t.count {
        for c in t.columns { if !t.valid(row, c) { abort(str(name, ".", c.name, " at ", row)); } }
    }
    let raw = storage::headers(spec.header);
    let text, tail, found = split_once(raw, 0);
    var nodes:   json::Node[>..] = [];
    var strings: u8[>..]         = [];
    let root, err = json::parse(text, nodes, strings);
    guard root else { abort(err); return 0; }
    var n = 0;
    var fields = 0;
    json::each(root) { node =>
        let key, present = json::as_string(json::member(node, "name"));
        let unique, valid = json::as_bool(json::member(node, "unique"));
        if !present || !valid || fields >= t.columns.len || t.columns[fields].name != key { abort(str(name, " header mismatch")); }
        if unique { check_keys(t, t.columns[fields], name); n++; }
        fields++;
    };
    if fields != t.columns.len { abort(name); }
    return n;
}

fn verify(root: u8[:], id: i64, patch: u8[:]) {
    let tables = game::catalog(id, patch);
    var paths: u8[][>..] = [];
    for spec in tables {
        for p in game::candidates(spec.name, spec.name, id, "English", id == 2) { paths.push(copy(p)); }
    }
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index) { abort("bundle index"); }
    var checked = 0;
    var keys = 0;
    var errors = 0;
    for &spec in tables {
        for path in game::candidates(spec.name, spec.name, id, "English", id == 2) {
            var data: u8[>..] = [];
            var present = false;
            if !storage::load_checked(root, path, index, data, present) {
                if present { abort(str("Unreadable ", path)); }
                continue;
            }
            let word = if ends_with(path, ".dat") { 4 } else { 8 };
            let cols = game::layout(spec.description, word);
            let t = game::open_dat(data, cols, word);
            if t.width == 0 { print("Unexpected layout: ", path); errors++; break; }
            keys += check_table(t, spec);
            checked++;
            break;
        }
    }
    print("PoE ", id, ": ", checked, " tables, ", keys, " unique columns, ", tables.len - checked - errors, " absent, ", errors, " errors");
    if checked == 0 || errors != 0 { abort("client validation failed"); }
}

fn main() {
    let list = game::layout("Keys:ref|list|ref|out", 8);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    binary::write_u64le(data, 4);
    binary::write_u64le(data, 8);
    data.resize(28, 0xbb);
    for value in [0, -16843010, -0x101010101010102, 42] {
        binary::write_i64le(data, value);
        binary::write_i64le(data, 42);
    }
    let table = game::open_dat(data, list, 8);
    var keys = game::RowIndex {};
    if !keys.build(table, list[0]) || keys.count() != 3 || keys.lookup(0) != 0 || keys.lookup(-16843010) != 0 || keys.lookup(1) != -1 { abort("padded unsigned keys and sentinels"); }
    data[76] = 0;
    var duplicates = game::RowIndex {};
    if duplicates.build(table, list[0]) { abort("duplicate list key"); }
    let argv = args();
    if argv.len == 1 { verify("tests/fixtures/minimal_data", 1, ""); }
    else if argv.len == 4 && (argv[1] == "1" || argv[1] == "2") { verify(argv[2], if argv[1] == "1" { 1 } else { 2 }, argv[3]); }
    else { abort("expected GAME ROOT PATCH"); }
}
