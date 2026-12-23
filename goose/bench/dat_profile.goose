// Offline developer tool. See docs/plans/data-integrity.md for the report contract.
import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import os;
import std;
import json;
import dictionary;

struct Input { path: const u8[:], rows: i64, status: const u8[:] }

// Read one table at a time. Establish all bounds before checking links so
// forward references, cycles and empty targets are independent of scan order.
fn inspect(root: u8[:], paths: const u8[:][:], index: storage::Index&, spec: game::TableSpec) -> Input {
    for path in paths {
        var bytes: u8[>..] = [];
        var present = false;
        if !storage::load_checked(root, path, index, bytes, present) {
            if present { return Input { path, -1, "unreadable" }; }
            continue;
        }
        let word = if ends_with(path, ".dat") { 4 } else { 8 };
        let fields = game::layout(spec.description, word);
        let t = game::open_dat(bytes, fields, word);
        if t.width == 0 { return Input { path, -1, "bad_layout" }; }
        return Input { path, t.count, "ok" };
    }
    return Input { "-", -1, "missing" };
}

fn prop(field: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(field, key));
    return value;
}

struct Totals {
    records: i64 = 0, columns: i64 = 0, unknown: i64 = 0, cells: i64 = 0,
    values: i64 = 0, nulls: i64 = 0, elements: i64 = 0, malformed: i64 = 0,
    declared: i64 = 0, unavailable: i64 = 0, checked: i64 = 0, invalid: i64 = 0,
}

fn report(t: game::Table&, spec: game::TableSpec, bounds: dictionary<const u8[:], i64>&, totals: Totals&) {
    totals.records += t.count;
    totals.columns += t.columns.len;
    totals.cells += t.count * t.columns.len;
    let raw = storage::headers(spec.header);
    let headers = split(raw, 0);
    var nodes: json::Node[>..] = [];
    var decoded: u8[>..] = [];
    let fields, err = json::parse(headers[0], nodes, decoded);
    guard fields else { abort(err); }
    var i = 0;
    json::each(fields) { field =>
        let c = t.columns[i]; i++;
        if prop(field, "name") != c.name || prop(field, "type") != c.encoding { abort(spec.name); }
        let target = prop(field, "key");
        let offset, ok = json::as_i64(json::member(field, "key_offset"));
        var rows = -1;
        var link: const u8[:] = "none";
        if target.len > 0 {
            totals.declared++;
            let bound = bounds.get(target);
            if prop(field, "key_id").len > 0 || !ok || offset != 0 { link = "indirect"; }
            else if bound && bound >= 0 { rows = bound; link = "row"; }
            else { link = "unavailable"; totals.unavailable++; }
        } else if c.kind == game::Kind.Ref { link = "unbound"; }
        let p = profiling::profile(t, c, rows);
        if starts_with(c.name, "Unknown") { totals.unknown++; }
        if c.many { totals.elements += p.values + p.nulls; }
        totals.values += p.values;
        totals.nulls += p.nulls;
        totals.malformed += p.malformed;
        totals.checked += p.checked;
        totals.invalid += p.invalid;
        print("column\t", spec.name, "\t", c.name, "\t", c.encoding, "\t", link, "\t", target,
            "\t", p.values, "\t", p.nulls, "\t", p.distinct, "\t", p.empty_lists, "\t", p.malformed,
            "\t", p.checked, "\t", p.invalid, "\t", p.first_invalid, "\t", p.first_element, "\t", p.first_value, "\t", rows);
    };
    if i != t.columns.len { abort(spec.name); }
}

fn scan_input(root: u8[:], input: Input, index: storage::Index&, spec: game::TableSpec, bounds: dictionary<const u8[:], i64>&, totals: Totals&) {
    var bytes: u8[>..] = [];
    if !storage::load(root, input.path, index, bytes) { abort(input.path); }
    let word = if ends_with(input.path, ".dat") { 4 } else { 8 };
    let columns = game::layout(spec.description, word);
    let t = game::open_dat(bytes, columns, word);
    if t.width == 0 || t.count != input.rows { abort(input.path); }
    report(t, spec, bounds, totals);
}

fn main() {
    let a = args();
    if a.len != 4 || (a[1] != "1" && a[1] != "2") || !source::valid_patch(a[2]) || !is_dir(a[3]) {
        abort("expected GAME (1 or 2), PATCH and existing client directory");
    }
    let id = if a[1] == "1" { 1 } else { 2 };
    let root = a[3];
    let build = source::client_build(root, a[2]);
    if build.failed { abort(build.text); }
    let specs = game::catalog(id, a[2]);
    var paths: const u8[:][>..] = [];
    var names: u8[>..] = [];
    var ends: i64[>..] = [];
    for spec in specs {
        for path in game::candidates(spec.name, spec.name, id, "English") {
            let pos = names.len;
            names.append(path);
            paths.push(names[pos..]);
        }
        ends.push(paths.len);
    }
    var index = storage::Index {};
    var scan = storage::DirectoryScan { id };
    if !storage::index_data(root, paths[..], index, -1, scan) { abort("invalid bundle index"); }
    print("build\t", id, "\t", a[2], "\t", game::layout_digest_for(id, a[2]));
    var known = dictionary<u64, bool> {};
    for path in paths { known.insert(storage::key(path, index.seed), true); }
    for path in scan.paths {
        if (ends_with(path, ".datc64") || ends_with(path, ".dat64") || ends_with(path, ".dat")) && !known.contains(storage::key(path, index.seed)) {
            print("uncatalogued\t", path);
        }
    }
    var inputs: Input[>..] = [];
    var bounds = dictionary<const u8[:], i64> {};
    var start = 0;
    for spec, i in specs {
        let input = inspect(root, paths[start..ends[i]], index, spec);
        inputs.push(input);
        bounds.insert(spec.name, input.rows);
        start = ends[i];
        print("table\t", spec.name, "\t", input.status, "\t", input.path, "\t", input.rows);
    }
    var totals = Totals {};
    var count = 0;
    for input, i in inputs {
        if input.rows < 0 { continue; }
        scan_input(root, input, index, specs[i], bounds, totals);
        count++;
    }
    print("summary\trecords\t", totals.records, "\tcolumns\t", totals.columns, "\tunknown\t", totals.unknown,
        "\tcells\t", totals.cells, "\tvalues\t", totals.values, "\tnulls\t", totals.nulls, "\telements\t", totals.elements,
        "\tmalformed\t", totals.malformed, "\tdeclared\t", totals.declared, "\tunavailable\t", totals.unavailable,
        "\tchecked\t", totals.checked, "\tinvalid\t", totals.invalid);
    print("end\t", count, "\t", specs.len);
}
