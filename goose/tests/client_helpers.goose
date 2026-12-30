import game from "../game";
import storage from "../storage";
import os;
import std;
import json;
import binary;
import testing;

fn check_keys<T>(t: T&, table: game::Table&, col: game::Column, name: u8[:]) {
    var keys = game::RowIndex {};
    let built = keys.build(table, col);
    if !built { t.check(false, str(name, ".", col.name, " duplicate or unreadable key")); }
    t.check(built);
    var expected = 0;
    for row in table.count {
        let values, ok = table.values(row, col);
        if !ok { t.check(false, name); }
        t.check(ok);
        for i in values.count {
            if values.missing(i) { continue; }
            expected++;
            if col.kind == game::Kind.Text {
                let key, good = table.string_at(values.integer(i));
                let valid = good && keys.lookup(key) == row;
                if !valid { t.check(false, str(name, ".", col.name, " invalid string index")); }
                t.check(valid);
            } else {
                let actual = keys.lookup(values.integer(i));
                if actual != row { t.check(false, str(name, ".", col.name, " invalid numeric index")); }
                t.equal(actual, row);
            }
        }
    }
    if expected != keys.count() { t.check(false, str(name, ".", col.name, " unexpected index entries")); }
    t.equal(expected, keys.count());
}

fn check_table<T>(t: T&, table: game::Table&, spec: game::TableSpec&) -> i64 {
    let name = spec.name;
    let shape = table.width != 0 && table.columns.len != 0 && binary::u32le(table.data, 0) == table.count && table.count * table.width == table.base - 4;
    if !shape { t.check(false, name); }
    t.check(shape);
    for row in table.count {
        for c in table.columns {
            let valid = table.valid(row, c);
            if !valid { t.check(false, str(name, ".", c.name, " at ", row)); }
            t.check(valid);
        }
    }
    let raw = storage::headers(spec.header);
    let text, tail, found = split_once(raw, 0);
    var nodes:   json::Node[>..] = [];
    var strings: u8[>..]         = [];
    let root, err = json::parse(text, nodes, strings);
    guard root else { t.check(false, err); return 0; }
    var n = 0;
    var fields = 0;
    json::each(root) { node =>
        let key, present = json::as_string(json::member(node, "name"));
        let unique, valid = json::as_bool(json::member(node, "unique"));
        let matches = present && valid && fields < table.columns.len && table.columns[fields].name == key;
        if !matches { t.check(false, str(name, " header mismatch")); }
        t.check(matches);
        if unique { check_keys(t, table, table.columns[fields], name); n++; }
        fields++;
    };
    if fields != table.columns.len { t.check(false, name); }
    t.equal(fields, table.columns.len);
    return n;
}

fn core_table(name: u8[:]) -> bool {
    return any(["BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat", "Mods.dat"]) { name == it };
}

fn check_core<T>(t: T&, table: game::Table&, name: u8[:], id: i64, patch: u8[:]) {
    if table.count <= 0 { t.check(false, name); }
    t.check(table.count > 0);
    if name == "Mods.dat" {
        let domains = game::mod_domains(id == 1, patch);
        let generations = game::mod_generations(id == 1);
        for col, j in [table.column("Domain"), table.column("GenerationType")] {
            for i in table.count {
                let x = table.cells(i, col);
                let code = x.integer(0);
                let labels = if j == 0 { domains[..] } else { generations[..] };
                let ok = code >= 1 && code <= labels.len && labels[code - 1] != "-";
                if !ok { t.check(false, str(col.name, " ", code)); }
                t.check(ok);
            }
        }
        return;
    }
    let counts = [[5496, 118, 1191, 27299], [5921, 124, 1492, 30149], [5921, 124, 1492, 30151], [5670, 105, 860, 23651], [5670, 105, 860, 23661]];
    for version, j in ["0.5.5.10", "1.0.0.2.8", "1.0.0.5.2", "3.30.0.6", "3.30.0.9"] {
        if patch != version && !(j == 1 && patch == "1.0.0.4.3") { continue; }
        for table_name, k in ["BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat"] {
            if name == table_name {
                if table.count != counts[j][k] { t.check(false, str(name, " rows: ", table.count)); }
                t.equal(table.count, counts[j][k]);
            }
        }
    }
}

fn verify<T>(t: T&, root: u8[:], id: i64, patch: u8[:], core: bool = false) {
    let tables = game::catalog(id, patch);
    var paths: u8[][>..] = [];
    for spec in tables {
        if core && !core_table(spec.name) { continue; }
        for p in game::candidates(spec.name, spec.name, id, "English", id == 2) { paths.push(copy(p)); }
    }
    var index = storage::Index {};
    let indexed = storage::index_data(root, paths[..], index);
    if !indexed { t.check(false, "bundle index"); }
    t.check(indexed);
    var checked = 0;
    var keys = 0;
    for &spec in tables {
        if core && !core_table(spec.name) { continue; }
        for path in game::candidates(spec.name, spec.name, id, "English", id == 2) {
            var data: u8[>..] = [];
            var present = false;
            let loaded = storage::load_checked(root, path, index, data, present);
            if !loaded {
                if present { t.check(false, str("Unreadable ", path)); }
                continue;
            }
            let word = if ends_with(path, ".dat") { 4 } else { 8 };
            let cols = game::layout(spec.description, word);
            let table = game::open_dat(data, cols, word);
            if table.width == 0 { t.check(false, str("Unexpected layout: ", path)); }
            if core_table(spec.name) { check_core(t, table, spec.name, id, patch); }
            keys += check_table(t, table, spec);
            checked++;
            break;
        }
    }
    let bad = checked == 0 || (core && checked != 5);
    if bad { t.check(false, "client validation failed"); }
    t.check(!bad);
}
