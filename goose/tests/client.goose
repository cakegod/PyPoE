import game from "../game";
import storage from "../storage";
import os;
import std;
import json;
import binary;
import testing from "../../tools/vendor/goose-test/testing";

fn check_keys<T>(t: T&, table: game::Table&, col: game::Column, name: u8[:]) {
    var keys = game::RowIndex {};
    let built = keys.build(table, col);
    if !built { t.fail(str(name, ".", col.name, " duplicate or unreadable key")); }
    t.truth(built);
    var expected = 0;
    for row in table.count {
        let values, ok = table.values(row, col);
        if !ok { t.fail(name); }
        t.truth(ok);
        for i in values.count {
            if values.missing(i) { continue; }
            expected++;
            if col.kind == game::Kind.Text {
                let key, good = table.string_at(values.integer(i));
                let valid = good && keys.lookup(key) == row;
                if !valid { t.fail(str(name, ".", col.name, " invalid string index")); }
                t.truth(valid);
            } else {
                let actual = keys.lookup(values.integer(i));
                if actual != row { t.fail(str(name, ".", col.name, " invalid numeric index")); }
                t.equal(actual, row);
            }
        }
    }
    if expected != keys.count() { t.fail(str(name, ".", col.name, " unexpected index entries")); }
    t.equal(expected, keys.count());
}

fn check_table<T>(t: T&, table: game::Table&, spec: game::TableSpec&) -> i64 {
    let name = spec.name;
    let shape = table.width != 0 && table.columns.len != 0 && binary::u32le(table.data, 0) == table.count && table.count * table.width == table.base - 4;
    if !shape { t.fail(name); }
    t.truth(shape);
    for row in table.count {
        for c in table.columns {
            let valid = table.valid(row, c);
            if !valid { t.fail(str(name, ".", c.name, " at ", row)); }
            t.truth(valid);
        }
    }
    let raw = storage::headers(spec.header);
    let text, tail, found = split_once(raw, 0);
    var nodes:   json::Node[>..] = [];
    var strings: u8[>..]         = [];
    let root, err = json::parse(text, nodes, strings);
    guard root else { t.fail(err); return 0; }
    var n = 0;
    var fields = 0;
    json::each(root) { node =>
        let key, present = json::as_string(json::member(node, "name"));
        let unique, valid = json::as_bool(json::member(node, "unique"));
        let matches = present && valid && fields < table.columns.len && table.columns[fields].name == key;
        if !matches { t.fail(str(name, " header mismatch")); }
        t.truth(matches);
        if unique { check_keys(t, table, table.columns[fields], name); n++; }
        fields++;
    };
    if fields != table.columns.len { t.fail(name); }
    t.equal(fields, table.columns.len);
    return n;
}

fn core_table(name: u8[:]) -> bool {
    return any(["BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat", "Mods.dat"]) { name == it };
}

fn check_core<T>(t: T&, table: game::Table&, name: u8[:], id: i64, patch: u8[:]) {
    if table.count <= 0 { t.fail(name); }
    t.truth(table.count > 0);
    if name == "Mods.dat" {
        let domains = game::mod_domains(id == 1, patch);
        let generations = game::mod_generations(id == 1);
        for col, j in [table.column("Domain"), table.column("GenerationType")] {
            for i in table.count {
                let x = table.cells(i, col);
                let code = x.integer(0);
                let labels = if j == 0 { domains[..] } else { generations[..] };
                let ok = code >= 1 && code <= labels.len && labels[code - 1] != "-";
                if !ok { t.fail(str(col.name, " ", code)); }
                t.truth(ok);
            }
        }
        return;
    }
    let counts = [[5496, 118, 1191, 27299], [5921, 124, 1492, 30149], [5921, 124, 1492, 30151], [5670, 105, 860, 23651], [5670, 105, 860, 23661]];
    for version, j in ["0.5.5.10", "1.0.0.2.8", "1.0.0.5.2", "3.30.0.6", "3.30.0.9"] {
        if patch != version && !(j == 1 && patch == "1.0.0.4.3") { continue; }
        for table_name, k in ["BaseItemTypes.dat", "ItemClasses.dat", "SkillGems.dat", "Stats.dat"] {
            if name == table_name {
                if table.count != counts[j][k] { t.fail(str(name, " rows: ", table.count)); }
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
    if !indexed { t.fail("bundle index"); }
    t.truth(indexed);
    var checked = 0;
    var keys = 0;
    for &spec in tables {
        if core && !core_table(spec.name) { continue; }
        for path in game::candidates(spec.name, spec.name, id, "English", id == 2) {
            var data: u8[>..] = [];
            var present = false;
            let loaded = storage::load_checked(root, path, index, data, present);
            if !loaded {
                if present { t.fail(str("Unreadable ", path)); }
                continue;
            }
            let word = if ends_with(path, ".dat") { 4 } else { 8 };
            let cols = game::layout(spec.description, word);
            let table = game::open_dat(data, cols, word);
            if table.width == 0 { t.fail(str("Unexpected layout: ", path)); }
            if core_table(spec.name) { check_core(t, table, spec.name, id, patch); }
            keys += check_table(t, table, spec);
            checked++;
            break;
        }
    }
    let bad = checked == 0 || (core && checked != 5);
    if bad { t.fail("client validation failed"); }
    t.truth(!bad);
}

fn test_mod_helpers(t: Test&) {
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
    let built = keys.build(table, list[0]);
    let key_shape = built && keys.count() == 3 && keys.lookup(0) == 0 && keys.lookup(-16843010) == 0 && keys.lookup(1) == -1;
    if !key_shape { t.fail("padded unsigned keys and sentinels"); }
    t.truth(key_shape);
    data[76] = 0;
    var duplicates = game::RowIndex {};
    let duplicate_built = duplicates.build(table, list[0]);
    if duplicate_built { t.fail("duplicate list key"); }
    t.truth(!duplicate_built);
    for patch, j in ["0.5.5.10", "1.0.0.1", "1.0.0.2.8"] {
        let codes = game::mod_domains(false, patch);
        let tablet = if j == 0 { 34 } else { 36 };
        let numbering = game::mod_code(codes, "tablet") == tablet && game::mod_code(codes, "Vault Key") == tablet + 2;
        if !numbering { t.fail("domain numbering"); }
        t.truth(numbering);
        let descriptions = game::mod_csd(false, codes[tablet - 1], 1) == "tablet_stat_descriptions.csd" && game::mod_csd(false, codes[tablet + 1], 1) == "stat_descriptions.csd";
        if !descriptions { t.fail("tablet descriptions"); }
        t.truth(descriptions);
    }
    let charts = game::mod_domains(true, "");
    let chart = game::mod_csd(true, charts[38], 1) == "map_stat_descriptions.csd" && game::mod_csd(true, charts[38], 37) == "deepwater_implicit_stat_descriptions.csd";
    if !chart { t.fail("chart generation"); }
    t.truth(chart);
    for i in 6 {
        let matches = game::mod_matches(1, 1 + i % 2, i / 2, 0, 0, 0) && game::mod_matches(1, 1 + i % 2, i / 2, 0, 2, 2) == (i == 1 || i == 5);
        if !matches { t.fail("ruthless suffixes"); }
        t.truth(matches);
    }
}

fn test_minimal_client(t: Test&) {
    var repo: u8[>..] = [];
    let root = if env("PYPOE_TEST_REPO", repo) && repo.len > 0 { str(repo, "/tests/fixtures/minimal_data") } else { str("tests/fixtures/minimal_data") };
    verify(t, root, 1, "", false);
}

fn test_external_client(t: Test&) {
    var root: u8[>..] = [];
    if !env("PYPOE_CLIENT_ROOT", root) || root.len == 0 {
        t.skip("set PYPOE_CLIENT_ROOT, PYPOE_CLIENT_GAME, PYPOE_CLIENT_PATCH and optional PYPOE_CLIENT_CORE=1 for external client validation");
    }
    var game_text: u8[>..] = [];
    let have_game = env("PYPOE_CLIENT_GAME", game_text);
    if have_game && game_text != "1" && game_text != "2" { t.fail("PYPOE_CLIENT_GAME must be 1 or 2"); }
    let game = if have_game && game_text == "2" { 2 } else { 1 };
    var patch: u8[>..] = [];
    env("PYPOE_CLIENT_PATCH", patch);
    var core_text: u8[>..] = [];
    let core = env("PYPOE_CLIENT_CORE", core_text) && core_text == "1";
    verify(t, root, game, patch, core);
}
