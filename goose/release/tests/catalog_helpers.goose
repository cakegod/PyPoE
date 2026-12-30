import release from "..";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import binary;
import json;
import std;
import process;
import testing;

// ---------------------------------------------------------------------------
// Native catalog builder, manifest and release tests ported from
// tests/unit/wiki/poe2/test_catalog.py.
// ---------------------------------------------------------------------------

const IDX_64:           const u8[:] = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const AUDIT_043_INDEX:  const u8[:] = "5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4";
const AUDIT_043_LAYOUT: const u8[:] = "55b061030c262a27cb9f810198b6ede05e515ae45fe2905e025f2b0b6d72130a";

root struct RecordsData { bytes: u8[>..] = [], cells: release::Cell[>..] = [] }

fn padded(out: u8[>..]&, value: i64, width: i64) {
    var digits = 1;
    var v = value;
    while v >= 10 { v /= 10; digits++; }
    for i in width - digits { out.push('0'); }
    format(out, value);
}

fn make_records(data: RecordsData&, override: i64, count: i64 = 120) {
    var starts: i64[>..] = [];
    var lens:   i64[>..] = [];
    for n in count {
        starts.push(data.bytes.len);
        data.bytes.append("Row");
        padded(data.bytes, n, 3);
        lens.push(data.bytes.len - starts[n]);
    }
    for n in count {
        let start = starts[n];
        let id = data.bytes[start..start + lens[n]];
        let text = if n == 111 { "a\nb\t\"x\"\\y ç 😀" } else if n == 112 { "\"; error(\"x\"); --" } else { "x" };
        let tags = if n == 11 { "{nil,1,nil,0,1}" } else if n == 12 { "{}" } else if n == 13 { "{nil,nil}" } else if n == 14 { "{0,99,1}" } else { "{0,1}" };
        data.cells.push(release::text_cell(id));
        data.cells.push(release::int_cell(n - 2 + (if n == 0 { override } else { 0 })));
        data.cells.push(release::nil_cell());
        data.cells.push(release::text_cell(text));
        data.cells.push(release::bool_cell(false));
        data.cells.push(release::int_cell(0));
        data.cells.push(release::raw_cell(tags));
    }
}

fn shard_file(cat: release::Catalog&, digest: u8[:], raw: u8[>..]&) -> bool {
    let at = release::find_shard(cat, digest);
    if at < 0 { return false; }
    return read_file(cat.shards[at].path, raw);
}

fn shard_text(cat: release::Catalog&, digest: u8[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    if !shard_file(cat, digest, raw) { abort("missing shard file"); }
    return raw;
}

fn clear_shards(cat: release::Catalog&) {
    while cat.shards.len > 0 {
        var digest: u8[>..] = [];
        digest.append(cat.shards[0].digest);
        release::remove_shard(cat, digest[..]);
    }
}

fn add_records<T>(t: T&, cat: release::Catalog&, data: RecordsData&, override: i64, name: u8[:] = "Records", expected: i64 = -1) -> release::Dataset {
    make_records(data, override);
    let fields: const u8[:][] = ["Id", "Value", "Nullable", "Text", "Visible", "Target", "Tags"];
    let types:  const u8[:][] = ["ref|string", "int", "int", "ref|string", "bool", "ref|out", "ref|list|ref|out"];
    let links = [release::ColumnLink { "Target", "Lookup", 0, "" }, release::ColumnLink { "Tags", "Lookup", 0, "" }];
    var ds = release::Dataset {};
    let err = release::add_rows(cat, name, fields[..], types[..], "Id", data.cells[..], expected, &ds, links[..]);
    t.equal(err, "");
    return ds;
}

fn add_empty<T>(t: T&, cat: release::Catalog&, name: u8[:]) -> release::Dataset {
    let no_fields: const u8[:][] = [];
    let no_types:  const u8[:][] = [];
    var no_cells: release::Cell[>..] = [];
    var ds = release::Dataset {};
    let err = release::add_rows(cat, name, no_fields[..], no_types[..], "", no_cells[..], -1, &ds);
    t.equal(err, "");
    t.equal(ds.count, 0);
    return ds;
}

fn read_parsed<T>(t: T&, text: u8[:], manifest: release::Manifest&) {
    let err = release::read_manifest(text, manifest);
    t.equal(err, "");
}

fn join_lines(a: u8[:], b: u8[:], c: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.append(a); out.push('\n');
    out.append(b); out.push('\n');
    out.append(c);
    return out;
}

fn rehashed_manifest(body: u8[:]) -> u8[>..] {
    return str("-- PyPoE ", release::catalog_digest(body), "\n", body);
}

// ---------------------------------------------------------------------------
// Native catalog builder tests ported from catalog_builder.py and added for
// the discovery, materialization, rollback and output paths.
// ---------------------------------------------------------------------------

fn checked_float_literal<T>(t: T&, value: f64, expected: u8[:]) {
    var out: u8[>..] = [];
    t.check(release::lua_float_literal(&out, value));
    t.equal(out, expected);
}

fn empty_marker() -> u8[>..] {
    var raw: u8[4]   = [0; 4];
    var out: u8[>..] = [];
    out.append(raw[..]);
    for i in 8 { out.push(0xbb); }
    return out;
}

fn builder_file<T>(t: T&, path: u8[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    if !read_file(path, raw) { t.check(false, str("cannot read file: ", path)); }
    return raw;
}

fn outcome_at<T>(t: T&, cat: release::Catalog&, name: u8[:]) -> i64 {
    for o, i in cat.outcomes { if o.name == name { return i; } }
    t.check(false, str("missing outcome: ", name));
    return -1;
}

fn append_utf16_string(out: u8[>..]&, text: u8[:], double_zero: bool) {
    each_utf8(text) { cp => binary::write_u16le(out, cp as u16); };
    binary::write_u16le(out, 0);
    if double_zero { binary::write_u16le(out, 0); }
}

fn language_fixture() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    let names = [
        ["English", "English", "en-US", "en"],
        ["Français", "Français", "fr-FR", "fr"],
    ];
    for row, i in names {
        binary::write_u32le(raw, i as u32);
        for value in row { append_utf16_string(raw, value, false); }
        binary::write_u32le(raw, 1);
        binary::write_u32le(raw, 0);
        binary::write_u32le(raw, 2);
    }
    return raw;
}

fn mat_fixture() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, 1);
    binary::write_u64le(raw, 10);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u32le(raw, 1);
    binary::write_u64le(raw, 20);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u16le(raw, 0);
    binary::write_u16le(raw, 65535);
    return raw;
}

fn int_pairs_dat(first: i64[:], second: i64[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, first.len as u32);
    for i in first.len {
        binary::write_i32le(raw, first[i] as i32);
        binary::write_i32le(raw, second[i] as i32);
    }
    for i in 8 { raw.push(0xbb); }
    return raw;
}

fn ballistic_dat() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 8);
    binary::write_f32le(raw, 0.0);
    binary::write_f32le(raw, 1.5);
    binary::write_i32le(raw, 42);
    raw.push(1);
    binary::write_i32le(raw, 0);
    raw.push(0);
    binary::write_u64le(raw, 18);
    binary::write_f32le(raw, -2.5);
    binary::write_f32le(raw, 0.0);
    binary::write_u32le(raw, 0xfefefefe);
    raw.push(0);
    binary::write_i32le(raw, -1);
    raw.push(2);
    for i in 8 { raw.push(0xbb); }
    append_utf16_string(raw, "IdA", true);
    append_utf16_string(raw, "IdB", true);
    return raw;
}
