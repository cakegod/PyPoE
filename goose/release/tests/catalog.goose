import release from "..";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import binary;
import json;
import std;
import process from "../../../tools/vendor/goose-test/process";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_catalog_references(t: Test&) {
    var tests = 0;
    for line in split(embed_file("fixtures/catalog.jsonl"), '\n') {
        if line.len == 0 { continue; }
        t.context("catalog line", line) {
            var doc:     json::Node[>..] = [];
            var decoded: u8[>..]         = [];
            let root, err = json::parse(line, doc, decoded);
            guard root else { t.fail(err); }
            let count, ok = json::as_i64(json::member(root, "count"));
            let reason = release::string_field(root, "reason");
            var refs: const u8[:][>..] = [];
            let result = release::referenced_shards(release::string_field(root, "text"), count, refs);
            t.truth(ok);
            t.truth((result.len == 0) == (reason.len == 0));
            t.contains(result, reason);
            var n = 0;
            let expected = json::member(root, "expected");
            guard expected else { t.fail(line); }
            json::each(expected) { node =>
                let hash, valid = json::as_string(node);
                t.truth(valid);
                if !valid { t.fail(line); }
                t.truth(any(refs) { it == hash });
                n++;
            };
            t.equal(refs.len, n);
            tests++;
        };
    }
    t.truth(tests >= 23);
}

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

fn test_lua_query_uses_real_shards_and_preserves_null_zero_and_false(t: Test&) {
    var lua: const u8[:] = "";
    for executable in ["lua5.1", "luajit", "lua", "texlua"] {
        let status, _, _ = t.command([executable, "-v"]);
        if status == 0 { lua = executable; break; }
    }
    if lua.len == 0 { t.skip("requires a Lua interpreter for the packaged Scribunto reader"); }
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(catalog, root, "1.2.3.4", 1600, none[..], "");
    var records = RecordsData {};
    let projected = add_records(t, catalog, records, 0);
    t.equal(projected.count, 120);
    var ds = release::Dataset {};
    let lookup = [release::text_cell("duplicate"), release::text_cell("Flame"), release::text_cell("duplicate"), release::text_cell("Water"),
                  release::text_cell(""), release::text_cell("Earth")];
    t.equal(release::add_rows(&catalog, "Lookup", ["Id", "Name"], ["ref|string", "ref|string"], "Id", lookup[..], 3, &ds), "");
    t.equal(release::add_rows(&catalog, "Anonymous", ["Cost"], ["int"], "", [release::int_cell(0), release::int_cell(7)], 2, &ds), "");
    t.truth(catalog.shards.len > 6);
    var previous = release::Manifest {};
    t.write_fixture(root, "catalog.lua", release::manifest(&catalog, &previous));
    let script = t.repo_path("goose/release/tests/fixtures/catalog.lua");
    let reader = t.repo_path("pypoe/wiki/poe2/site/PyPoE.lua");
    let _, _ = t.expect([lua, script[..], reader[..], root[..]], ProcessOptions {});
}

fn test_patch_changes_only_one_shard_and_its_directory(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var first = release::Catalog {};
    release::init(&first, str(root, "/old"), "1.0", 1600, none[..], "");
    var old_rows = RecordsData {};
    let old = add_records(t, &first, &old_rows, 0);
    var other = release::Catalog {};
    release::init(&other, str(root, "/new"), "1.1", 1600, none[..], "");
    var new_rows = RecordsData {};
    let fresh = add_records(t, &other, &new_rows, 1);
    var new_only = 0;
    var shared = 0;
    for shard in other.shards {
        if release::find_shard(&first, shard.digest) < 0 { new_only++; } else { shared++; }
    }
    t.equal(new_only, 2);
    t.truth(shared > 0);
    for shard in other.shards {
        var raw: u8[>..] = [];
        t.truth(read_file(shard.path, raw));
        t.truth(raw.len <= 1600);
        t.truth(release::catalog_digest(raw[..]) == shard.digest);
    }
    t.truth(old.digest != fresh.digest);
}

fn test_catalog_retains_failed_table_with_actual_build(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var first = release::Catalog {};
    release::init(&first, root, "1.0", 196608, none[..], "");
    var rows = RecordsData {};
    let records = add_records(t, &first, &rows, 0);
    var empty = release::Manifest {};
    var first_text = release::manifest(&first, &empty);
    var old = release::Manifest {};
    read_parsed(t, first_text[..], &old);
    t.equal(old.datasets.len, 1);
    t.equal(old.datasets[0].name, "Records");
    t.equal(old.datasets[0].build, "1.0");
    t.equal(old.datasets[0].digest, records.digest);
    var second = release::Catalog {};
    release::init(&second, root, "1.1", 196608, none[..], "");
    let issue_err = release::record_issue(&second, "records", release::CatalogIssue.Error);
    t.equal(issue_err, "");
    var second_text = release::manifest(&second, &old);
    var carried = release::Manifest {};
    read_parsed(t, second_text[..], &carried);
    let at = release::find_dataset(carried.datasets[..], "Records");
    t.truth(at >= 0);
    t.equal(carried.datasets[at].build, "1.0");
    t.equal(carried.datasets[at].count, 120);
    var edited = str(first_text[..], " -- changed");
    var rejected = release::Manifest {};
    let err = release::read_manifest(edited[..], &rejected);
    t.contains(err, "edited");
}

fn test_zero_is_an_id_and_never_the_blank_group(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", 196608, none[..], "");
    let fields: const u8[:][] = ["Id"];
    let types:  const u8[:][] = ["int"];
    var flat: release::Cell[>..] = [];
    flat.push(release::int_cell(0));
    flat.push(release::nil_cell());
    var entry = release::Dataset {};
    let err = release::add_rows(&catalog, "Numbers", fields[..], types[..], "Id", flat[..], -1, &entry);
    t.equal(err, "");
    let blank = release::unindexed_rows(&catalog, "Numbers", "");
    t.equal(blank.len, 1);
    t.equal(blank[0], 1);
    t.equal(release::unindexed_rows(&catalog, "Numbers", "0").len, 0);
    t.contains(shard_text(&catalog, entry.digest)[..], "[\"ids\"]={[\"0\"]=1}");
    var repeated_cells: release::Cell[>..] = [];
    repeated_cells.push(release::int_cell(0));
    repeated_cells.push(release::int_cell(0));
    var repeated = release::Dataset {};
    let err2 = release::add_rows(&catalog, "Repeated", fields[..], types[..], "Id", repeated_cells[..], -1, &repeated);
    t.equal(err2, "");
    let rows_seen = release::unindexed_rows(&catalog, "Repeated", "0");
    t.equal(rows_seen.len, 2);
    t.equal(rows_seen[0], 0);
    t.equal(rows_seen[1], 1);
}

fn test_missing_and_duplicate_ids_report_exact_rows_without_changing_lua_keys(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", 196608, none[..], "");
    let fields: const u8[:][] = ["Id"];
    let types:  const u8[:][] = ["ref|string"];
    var flat: release::Cell[>..] = [];
    for value in ["dup", "", "dup", "nil", "dup"] {
        flat.push(if value == "nil" { release::nil_cell() } else { release::text_cell(value) });
    }
    var entry = release::Dataset {};
    let err = release::add_rows(&catalog, "Lookup", fields[..], types[..], "Id", flat[..], -1, &entry);
    t.equal(err, "");
    let dup = release::unindexed_rows(&catalog, "Lookup", "dup");
    let blank = release::unindexed_rows(&catalog, "Lookup", "");
    t.equal(dup.len, 3);
    t.equal(dup[0], 0); t.equal(dup[1], 2); t.equal(dup[2], 4);
    t.equal(blank.len, 2);
    t.equal(blank[0], 1); t.equal(blank[1], 3);
    t.contains(shard_text(&catalog, entry.digest)[..], "[\"ids\"]={[\"dup\"]=0}");
}

fn test_shards_flush_at_fixed_boundaries_without_losing_duplicate_ids(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", 16384, none[..], "");
    let fields: const u8[:][] = ["Id"];
    let types:  const u8[:][] = ["ref|string"];
    var buf:    u8[>..]  = [];
    var starts: i64[>..] = [];
    var lens:   i64[>..] = [];
    for i in 4097 {
        if i % 2048 == 0 {
            starts.push(-1); lens.push(0);
        } else {
            starts.push(buf.len);
            buf.append("Entry");
            padded(buf, i, 4);
            lens.push(buf.len - starts[i]);
        }
    }
    var flat: release::Cell[>..] = [];
    for i in 4097 {
        if starts[i] < 0 { flat.push(release::text_cell("duplicate")); }
        else { flat.push(release::text_cell(buf[starts[i]..starts[i] + lens[i]])); }
    }
    var ds = release::Dataset {};
    let err = release::add_rows(&catalog, "Lookup", fields[..], types[..], "Id", flat[..], -1, &ds);
    t.equal(err, "");
    t.equal(ds.count, 4097);
    let dup = release::unindexed_rows(&catalog, "Lookup", "duplicate");
    t.equal(dup.len, 3);
    t.equal(dup[0], 0); t.equal(dup[1], 2048); t.equal(dup[2], 4096);
    t.truth(catalog.shards.len > 0);
}

fn test_utf8_rows_flush_as_soon_as_a_block_exceeds_the_byte_budget(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", 16384, none[..], "");
    let fields: const u8[:][] = ["Text"];
    let types:  const u8[:][] = ["ref|string"];
    var flat: release::Cell[>..] = [];
    for i in 2048 { flat.push(release::text_cell("火")); }
    flat.push(release::text_cell("end"));
    var ds = release::Dataset {};
    let err = release::add_rows(&catalog, "Text", fields[..], types[..], "", flat[..], -1, &ds);
    t.equal(err, "");
    t.equal(ds.count, 2049);
    let directory = shard_text(&catalog, ds.digest);
    var refs: const u8[:][>..] = [];
    let rerr = release::referenced_shards(directory[..], ds.count, refs);
    t.equal(rerr, "");
    t.equal(refs.len, catalog.shards.len - 1);
    for ref in refs {
        t.truth(release::find_shard(&catalog, ref) >= 0);
        t.truth(ref != ds.digest);
    }
    for shard in catalog.shards {
        if shard.digest != ds.digest {
            t.truth(any(refs) { it == shard.digest });
        }
    }
}

fn test_shards_split_only_above_the_exact_encoded_limit(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var text_buf: u8[>..] = [];
    for i in 250 { text_buf.append("é"); }
    let text = text_buf[..];
    var line_buf: u8[>..] = [];
    line_buf.push('{');
    line_buf.append(release::lua_string_literal(text));
    line_buf.push('}');
    let line = line_buf[..];
    var pair: u8[>..] = [];
    pair.append("return {");
    pair.append(line);
    pair.append(",\n");
    pair.append(line);
    pair.push('}');
    let page_bytes = pair.len;
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", page_bytes, none[..], "");
    let text_bang = str(text, "!");
    var plus_line_buf: u8[>..] = [];
    plus_line_buf.push('{');
    plus_line_buf.append(release::lua_string_literal(text_bang[..]));
    plus_line_buf.push('}');
    let plus_line = plus_line_buf[..];
    let fields: const u8[:][] = ["Text"];
    let types:  const u8[:][] = ["ref|string"];
    var flat: release::Cell[>..] = [];
    flat.push(release::text_cell(text));
    flat.push(release::text_cell(text));
    flat.push(release::text_cell(text));
    flat.push(release::text_cell(text_bang[..]));
    var ds = release::Dataset {};
    let err = release::add_rows(&catalog, "Text", fields[..], types[..], "", flat[..], -1, &ds);
    t.equal(err, "");
    let directory = shard_text(&catalog, ds.digest);
    let d_pair = release::catalog_digest(pair[..]);
    let single3 = str("return {", line, "}");
    let single4 = str("return {", plus_line, "}");
    let d3 = release::catalog_digest(single3[..]);
    let d4 = release::catalog_digest(single4[..]);
    t.equal(release::catalog_digest(str("return {", line, ",\n", line, "}")[..]), d_pair);
    var expected: u8[>..] = [];
    expected.append("[\"parts\"]={");
    expected.append("{2,"); expected.append(release::lua_string_literal(d_pair[..])); expected.push('}');
    expected.push(',');
    expected.append("{3,"); expected.append(release::lua_string_literal(d3[..])); expected.push('}');
    expected.push(',');
    expected.append("{4,"); expected.append(release::lua_string_literal(d4[..])); expected.push('}');
    expected.push('}');
    t.contains(directory[..], expected[..]);
    var refs: const u8[:][>..] = [];
    let rerr = release::referenced_shards(directory[..], ds.count, refs);
    t.equal(rerr, "");
    t.equal(refs.len, 3);
    t.truth(any(refs) { it == d_pair });
    t.truth(any(refs) { it == d3 });
    t.truth(any(refs) { it == d4 });
}

fn test_sorted_key_shards_retain_the_original_row_numbers_across_blocks(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", 65536, none[..], "");
    let fields: const u8[:][] = ["Id", "Text"];
    let types:  const u8[:][] = ["ref|string", "ref|string"];
    var buf:    u8[>..]  = [];
    var starts: i64[>..] = [];
    var lens:   i64[>..] = [];
    for i in 2049 {
        let n = 2048 - i;
        starts.push(buf.len);
        buf.append("Key");
        padded(buf, n, 4);
        lens.push(buf.len - starts[i]);
    }
    var flat: release::Cell[>..] = [];
    for i in 2049 {
        flat.push(release::text_cell(buf[starts[i]..starts[i] + lens[i]]));
        flat.push(release::text_cell("xxxxxxxxxxxxxxxxxxxxxxxx"));
    }
    var ds = release::Dataset {};
    let err = release::add_rows(&catalog, "Lookup", fields[..], types[..], "Id", flat[..], -1, &ds);
    t.equal(err, "");
    let directory = shard_text(&catalog, ds.digest);
    var first: u8[>..] = [];
    for i in 2048 {
        if i > 0 { first.append(",\n"); }
        first.append("[\"Key");
        padded(first, i, 4);
        format(first, "\"]=", 2049 - i);
    }
    let body1 = str("return {", first[..], "}");
    let d1 = release::catalog_digest(body1[..]);
    let d2 = release::catalog_digest("return {[\"Key2048\"]=1}");
    var expected: u8[>..] = [];
    expected.append("[\"keyParts\"]={");
    expected.append("{\"Key2047\","); expected.append(release::lua_string_literal(d1[..])); expected.push('}');
    expected.push(',');
    expected.append("{\"Key2048\","); expected.append(release::lua_string_literal(d2[..])); expected.push('}');
    expected.push('}');
    t.contains(directory[..], expected[..]);
    t.truth(release::find_shard(&catalog, d1[..]) >= 0);
    t.truth(release::find_shard(&catalog, d2[..]) >= 0);
}

fn test_manifest_rejects_rehashed_ambiguous_or_foreign_content(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0", 196608, none[..], "");
    var rows = RecordsData {};
    let ds = add_records(t, &catalog, &rows, 0);
    var empty = release::Manifest {};
    var text = release::manifest(&catalog, &empty);
    let lines = split(text[..], '\n');
    t.equal(lines.len, 4);
    // Foreign header.
    var custom_header: u8[>..] = [];
    format_replaced(custom_header, lines[1], "tables=", "custom=");
    let body2 = join_lines(custom_header[..], lines[2], lines[3]);
    var rejected2 = release::Manifest {};
    let err2 = release::read_manifest(rehashed_manifest(body2[..])[..], &rejected2);
    t.contains(err2, "catalog");
    // Invalid patch version.
    var bad_build: u8[>..] = [];
    format_replaced(bad_build, lines[2], "\"1.0\"", "\"1..0\"");
    let body3 = join_lines(lines[1], bad_build[..], lines[3]);
    var rejected3 = release::Manifest {};
    let err3 = release::read_manifest(rehashed_manifest(body3[..])[..], &rejected3);
    t.contains(err3, "catalog");
    // Duplicate casefolded table name.
    var duplicate_name: u8[>..] = [];
    format_replaced(duplicate_name, lines[2], "Records", "records");
    t.contains(duplicate_name[..], "\"records\"");
    var body1: u8[>..] = [];
    body1.append(lines[1]); body1.push('\n');
    body1.append(lines[2]); body1.push('\n');
    body1.append(duplicate_name[..]); body1.push('\n');
    body1.append(lines[3]);
    var rejected1 = release::Manifest {};
    let err1 = release::read_manifest(rehashed_manifest(body1[..])[..], &rejected1);
    t.contains(err1, "catalog");
    t.equal(ds.count, 120);
}

fn test_lua_literals_are_data_and_large_ids_are_exact(t: Test&) {
    let abc = release::catalog_digest("abc");
    t.truth(abc[..] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    let empty_hash = release::catalog_digest("");
    t.truth(empty_hash[..] == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    let big_id = release::lua_u64_literal(18446744073709551615);
    t.truth(big_id[..] == "\"18446744073709551615\"");
    var cells: release::Cell[>..] = [];
    cells.push(release::int_cell(0));
    cells.push(release::bool_cell(false));
    cells.push(release::nil_cell());
    cells.push(release::text_cell("\x00"));
    let cells_literal = release::lua_cells_literal(cells[..]);
    t.truth(cells_literal[..] == "{0,false,nil,\"\\000\"}");
    let map_literal = release::lua_map_literal("quote\"", "\\x");
    t.truth(map_literal[..] == "{[\"quote\\\"\"]=\"\\\\x\"}");
    var out: u8[>..] = [];
    let finite = release::lua_float_literal(&out, 0.0 / 0.0);
    t.truth(!finite);
    checked_float_literal(t, 1e15, "1000000000000000.0");
    checked_float_literal(t, 1.2e15, "1200000000000000.0");
    checked_float_literal(t, 1e16, "1e+16");
    checked_float_literal(t, 1e-5, "1e-05");
    checked_float_literal(t, 1e-4, "0.0001");
    checked_float_literal(t, -0.0, "-0.0");
}

fn test_only_exhaustive_single_build_results_can_be_released(t: Test&) {
    let root = t.sandbox();
    let expected: const u8[:][] = ["Known", "Absent"];
    var draft = release::Catalog {};
    release::init(&draft, root, "1.2", 196608, expected[..], "");
    var empty = add_empty(t, &draft, "Known");
    var none = release::Manifest {};
    var rel1 = release::ReleaseResult {};
    let err1 = release::validate_release(&draft, &none, "1.2", IDX_64, &rel1);
    t.contains(err1, "every discovered table");
    let duplicate = release::record_issue(&draft, "Known", release::CatalogIssue.Error);
    t.contains(duplicate, "Duplicate");
    let absent_err = release::record_issue(&draft, "Absent", release::CatalogIssue.Absent);
    t.equal(absent_err, "");
    var rel2 = release::ReleaseResult {};
    let err2 = release::validate_release(&draft, &none, "1.3", IDX_64, &rel2);
    t.contains(err2, "builds differ");
    var rel3 = release::ReleaseResult {};
    let err3 = release::validate_release(&draft, &none, "1.2", IDX_64, &rel3);
    t.equal(err3, "");
    var parsed = release::Manifest {};
    read_parsed(t, rel3.text[..], &parsed);
    t.equal(parsed.datasets.len, 1);
    let at = release::find_dataset(parsed.datasets[..], "Known");
    t.truth(at >= 0);
    t.equal(parsed.datasets[at].digest, empty.digest);
    t.equal(parsed.datasets[at].count, 0);
    t.equal(parsed.datasets[at].key, "");
    t.equal(parsed.datasets[at].build, "1.2");
    clear_shards(&draft);
    var rel4 = release::ReleaseResult {};
    let err4 = release::validate_release(&draft, &none, "1.2", IDX_64, &rel4);
    t.contains(err4, "directories");
}

fn test_a_missing_table_never_replaces_prior_data_with_zero_rows(t: Test&) {
    let root = t.sandbox();
    let none_expected: const u8[:][] = [];
    var old = release::Catalog {};
    release::init(&old, str(root, "/old"), "1.0", 196608, none_expected[..], "");
    var old_rows = RecordsData {};
    let previous = add_records(t, &old, &old_rows, 0, "Old");
    var no_previous = release::Manifest {};
    var old_text = release::manifest(&old, &no_previous);
    var old_manifest = release::Manifest {};
    read_parsed(t, old_text[..], &old_manifest);
    let expected: const u8[:][] = ["old", "Empty"];
    var fresh = release::Catalog {};
    release::init(&fresh, str(root, "/new"), "1.1", 196608, expected[..], "");
    let absent = release::record_issue(&fresh, "old", release::CatalogIssue.Absent);
    t.equal(absent, "");
    var empty = add_empty(t, &fresh, "Empty");
    var rel = release::ReleaseResult {};
    let err = release::validate_release(&fresh, &old_manifest, "1.1", IDX_64, &rel);
    t.equal(err, "");
    t.equal(rel.retained.len, 1);
    t.equal(rel.retained[0].name, "Old");
    t.equal(rel.retained[0].digest, previous.digest);
    t.equal(rel.retained[0].count, 120);
    var parsed = release::Manifest {};
    read_parsed(t, rel.text[..], &parsed);
    let old_at = release::find_dataset(parsed.datasets[..], "Old");
    t.truth(old_at >= 0);
    t.equal(parsed.datasets[old_at].count, 120);
    t.equal(parsed.datasets[old_at].build, "1.0");
    let empty_at = release::find_dataset(parsed.datasets[..], "Empty");
    t.truth(empty_at >= 0);
    t.equal(parsed.datasets[empty_at].count, 0);
    t.equal(parsed.datasets[empty_at].digest, empty.digest);
}

fn test_incomplete_catalog_with_a_valid_current_index_cannot_be_activated(t: Test&) {
    let root = t.sandbox();
    let expected: const u8[:][] = ["Stats"];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0.0.4.3", 196608, expected[..], AUDIT_043_LAYOUT);
    let stats = add_empty(t, &catalog, "Stats");
    t.equal(stats.count, 0);
    var previous = release::Manifest {};
    var rel = release::ReleaseResult {};
    let err = release::validate_release(&catalog, &previous, "1.0.0.4.3", AUDIT_043_INDEX, &rel);
    t.contains(err, "Incomplete catalog");
}

fn test_matching_index_cannot_authorize_an_unreviewed_layout(t: Test&) {
    let root = t.sandbox();
    let expected:   const u8[:][] = ["Stats"];
    let bad_layout: const u8[:]   = "0000000000000000000000000000000000000000000000000000000000000000";
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.0.0.4.3", 196608, expected[..], bad_layout);
    let stats = add_empty(t, &catalog, "Stats");
    t.equal(stats.count, 0);
    var previous = release::Manifest {};
    var rel = release::ReleaseResult {};
    let err = release::validate_release(&catalog, &previous, "1.0.0.4.3", AUDIT_043_INDEX, &rel);
    t.contains(err, "Physical schema");
}

fn test_release_requires_exactly_the_reachable_verified_shards(t: Test&) {
    for damage in ["missing", "extra", "modified", "deleted"] {
        t.context(str("damage ", damage), damage) {
            let root = t.sandbox();
            let expected: const u8[:][] = ["Records"];
            var draft = release::Catalog {};
            release::init(&draft, root, "1.2", 1600, expected[..], "");
            var rows = RecordsData {};
            let ds = add_records(t, &draft, &rows, 0);
            var none = release::Manifest {};
            var release1 = release::ReleaseResult {};
            let err1 = release::validate_release(&draft, &none, "1.2", IDX_64, &release1);
            t.equal(err1, "");
            t.equal(release1.shards.len, draft.shards.len);
            for shard in release1.shards {
                t.truth(release::find_shard(&draft, shard.digest) >= 0);
            }
            var child: u8[>..] = [];
            for shard in draft.shards {
                if shard.digest != ds.digest { child.append(shard.digest); break; }
            }
            t.equal(child.len, 64);
            if damage == "missing" {
                release::remove_shard(&draft, child[..]);
            } else if damage == "extra" {
                var extra: u8[>..] = [];
                let serr = release::store(&draft, "42", extra);
                t.equal(serr, "");
            } else {
                let at = release::find_shard(&draft, child[..]);
                t.truth(at >= 0);
                var path: u8[>..] = [];
                path.append(draft.shards[at].path);
                if damage == "modified" {
                    t.truth(write_file(path[..], "return {}"));
                } else {
                    t.truth(delete_file(path[..]));
                }
            }
            var release2 = release::ReleaseResult {};
            let err2 = release::validate_release(&draft, &none, "1.2", IDX_64, &release2);
            t.contains(err2, "shard");
        };
    }
}

fn test_partial_table_cannot_claim_a_complete_dataset(t: Test&) {
    let root = t.sandbox();
    let none: const u8[:][] = [];
    var catalog = release::Catalog {};
    release::init(&catalog, root, "1.2", 196608, none[..], "");
    var data = RecordsData {};
    make_records(&data, 0, 119);
    let fields: const u8[:][] = ["Id", "Value", "Nullable", "Text", "Visible", "Target", "Tags"];
    let types:  const u8[:][] = ["ref|string", "int", "int", "ref|string", "bool", "ref|out", "ref|list|ref|out"];
    var ds = release::Dataset {};
    let err = release::add_rows(&catalog, "Records", fields[..], types[..], "Id", data.cells[..], 120, &ds);
    t.contains(err, "row count");
}

// ---------------------------------------------------------------------------
// Native catalog builder tests ported from catalog_builder.py and added for
// the discovery, materialization, rollback and output paths.
// ---------------------------------------------------------------------------

fn checked_float_literal<T>(t: T&, value: f64, expected: u8[:]) {
    var out: u8[>..] = [];
    t.truth(release::lua_float_literal(&out, value));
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
    if !read_file(path, raw) { t.fail(str("cannot read file: ", path)); }
    return raw;
}

fn outcome_at<T>(t: T&, cat: release::Catalog&, name: u8[:]) -> i64 {
    for o, i in cat.outcomes { if o.name == name { return i; } }
    t.fail(str("missing outcome: ", name));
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

fn test_builder_rejects_unpinned_or_unindexed_clients(t: Test&) {
    let root = t.sandbox();
    var catalog = release::Catalog {};
    var entries: release::TableFile[>..] = [];
    let pinned = "A pinned English PoE 2 client is required for catalog data";
    let unindexed = "An indexed PoE 2 client is required for table discovery";
    let wrong_game = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 1, language: "English", indexed: true };
    let missing_build = release::BuildInput { root: root, output: root, build: "", game_id: 2, language: "English", indexed: true };
    let bad_build = release::BuildInput { root: root, output: root, build: "not-a-patch", game_id: 2, language: "English", indexed: true };
    let wrong_language = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "French", indexed: true };
    let no_index = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: false };
    t.equal(release::build_catalog_with(wrong_game, entries[..], &catalog) { path, raw, failure => path.len < 0 }, pinned);
    t.equal(release::build_catalog_with(missing_build, entries[..], &catalog) { path, raw, failure => path.len < 0 }, pinned);
    t.equal(release::build_catalog_with(bad_build, entries[..], &catalog) { path, raw, failure => path.len < 0 }, pinned);
    t.equal(release::build_catalog_with(wrong_language, entries[..], &catalog) { path, raw, failure => path.len < 0 }, pinned);
    t.equal(release::build_catalog_with(no_index, entries[..], &catalog) { path, raw, failure => path.len < 0 }, unindexed);
    let valid = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: true };
    let err = release::build_catalog_with(valid, entries[..], &catalog) { path, raw, failure => path.len < 0 };
    t.equal(err, "");
    t.equal(catalog.outcomes.len, 0);
    let reuse = release::build_catalog_with(valid, entries[..], &catalog) { path, raw, failure => path.len < 0 };
    t.equal(reuse, "Catalog must be empty before building");
    t.equal(catalog.outcomes.len, 0);
    t.equal(builder_file(t, str(root, "/tables.json")), "{}\n");
    var none = release::Manifest {};
    t.equal(builder_file(t, str(root, "/catalog.lua")), release::manifest(&catalog, &none));
}

fn test_builder_discovers_tables_in_casefold_order(t: Test&) {
    var specs: game::TableSpec[>..] = [];
    specs.push(game::TableSpec { "Alpha.dat", 0, "" });
    specs.push(game::TableSpec { "MissingKnown.dat", 0, "" });
    let directories: const u8[:][] = [
        "Data/alpha.dat",
        "data/balance/alpha.datc64",
        "data/balance/Extra.dat64",
        "data/balance/extra.datc64",
        "data/balance/nested/Nested.dat",
        "Data/Other.dat",
        "data/balance/Wrong.dat.bin",
        "data/balance/NoExt",
        "data/not-a-table/ignored.dat",
    ];
    let present: const u8[:][] = [
        "Data/Balance/Alpha.datc64",
        "Data/Balance/Extra.datc64",
        "Data/Balance/Extra.dat64",
        "Data/Other.dat",
    ];
    var arena:   u8[>..]                 = [];
    var entries: release::TableFile[>..] = [];
    release::discover_tables(specs[..], directories[..], arena, entries) { path =>
        any(present) { it == path }
    };
    t.equal(entries.len, 4);
    let expected_keys: const u8[:][] = ["Alpha.dat", "Extra.dat", "MissingKnown.dat", "Other.dat"];
    let expected_paths: const u8[:][] = [
        "Data/Balance/Alpha.datc64", "Data/Balance/Extra.datc64", "", "Data/Other.dat",
    ];
    let expected_known = [true, false, true, false];
    for entry, i in entries {
        t.equal(entry.key, expected_keys[i]);
        t.equal(entry.path, expected_paths[i]);
        t.equal(entry.known, expected_known[i]);
    }
}

fn test_builder_materializes_inline_languages_mat_table_empty_and_unknown(t: Test&) {
    let root = t.sandbox();
    let languages_raw = language_fixture();
    let mat_raw = mat_fixture();
    let empty_raw = empty_marker();
    t.write_fixture(root, "Data/Balance/Languages.dat", languages_raw[..]);
    t.write_fixture(root, "Data/mat_table.dat", mat_raw[..]);
    t.write_fixture(root, "Empty.dat", empty_raw[..]);
    t.write_fixture(root, "Data/Balance/Unknown.dat64", "abc");
    t.write_fixture(root, "Data/MAT_TABLE.dat", "bad");
    var entries: release::TableFile[>..] = [];
    entries.push(release::TableFile { "Languages.dat", "Data/Balance/Languages.dat", false });
    entries.push(release::TableFile { "mat_table.dat", "Data/mat_table.dat", false });
    entries.push(release::TableFile { "Empty.dat", "Empty.dat", false });
    entries.push(release::TableFile { "Unknown.dat", "Data/Balance/Unknown.dat64", false });
    entries.push(release::TableFile { "BadMat.dat", "Data/MAT_TABLE.dat", false });
    entries.push(release::TableFile { "Unreadable.dat", "Data/Unreadable.dat", false });
    entries.push(release::TableFile { "Missing.dat", "", true });
    var catalog = release::Catalog {};
    let input = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: true };
    let err = release::build_catalog_with(input, entries[..], &catalog) { path, raw, failure =>
        read_file(str(root, "/", path), raw)
    };
    t.equal(err, "");
    t.equal(catalog.outcomes.len, entries.len);
    let languages_at = outcome_at(t, &catalog, "Languages");
    let mat_at = outcome_at(t, &catalog, "mat_table");
    let empty_at = outcome_at(t, &catalog, "Empty");
    let unknown_at = outcome_at(t, &catalog, "Unknown");
    let badmat_at = outcome_at(t, &catalog, "BadMat");
    let unreadable_at = outcome_at(t, &catalog, "Unreadable");
    let missing_at = outcome_at(t, &catalog, "Missing");
    t.equal(catalog.outcomes[languages_at].issue, 0);
    t.equal(catalog.outcomes[mat_at].issue, 0);
    t.equal(catalog.outcomes[empty_at].issue, 0);
    t.equal(catalog.outcomes[unknown_at].issue, 2);
    t.equal(catalog.outcomes[badmat_at].issue, 3);
    t.equal(catalog.outcomes[unreadable_at].issue, 3);
    t.equal(catalog.outcomes[missing_at].issue, 1);
    let lang_ds = catalog.outcomes[languages_at].dataset;
    let mat_ds = catalog.outcomes[mat_at].dataset;
    let empty_ds = catalog.outcomes[empty_at].dataset;
    t.equal(lang_ds.name, "Languages");
    t.equal(lang_ds.count, 2);
    t.equal(lang_ds.key, "Id");
    t.equal(lang_ds.build, "1.0.0.4.3");
    t.equal(mat_ds.name, "mat_table");
    t.equal(mat_ds.count, 2);
    t.equal(mat_ds.key, "");
    t.equal(empty_ds.name, "Empty");
    t.equal(empty_ds.count, 0);
    t.equal(empty_ds.key, "");
    t.equal(catalog.shards.len, 3);
    let lang_shard = shard_text(&catalog, lang_ds.digest);
    t.contains(lang_shard[..], "[\"fields\"]={\"Id\",\"Name\",\"NativeName\",\"Locale\",\"ShortCode\",\"Unknown0\",\"Unknown1\",\"Unknown2\"}");
    t.contains(lang_shard[..], "[\"types\"]={\"uint\",\"ref|string\",\"ref|string\",\"ref|string\",\"ref|string\",\"uint\",\"uint\",\"uint\"}");
    t.contains(lang_shard[..], "{0,\"English\",\"English\",\"en-US\",\"en\",1,0,2}");
    t.contains(lang_shard[..], "{1,\"Français\",\"Français\",\"fr-FR\",\"fr\",1,0,2}");
    let mat_shard = shard_text(&catalog, mat_ds.digest);
    t.contains(mat_shard[..], "[\"fields\"]={\"Section\",\"Key\",\"Unknown0\",\"Offset\",\"Words\"}");
    t.contains(mat_shard[..], "[\"types\"]={\"uint\",\"ulong\",\"ulong\",\"uint\",\"ref|list|ushort\"}");
    t.contains(mat_shard[..], "{1,10,\"18446744073709551615\",nil,nil}");
    t.contains(mat_shard[..], "{2,20,nil,0,{0,65535}}");
    let empty_shard = shard_text(&catalog, empty_ds.digest);
    t.contains(empty_shard[..], "[\"fields\"]={}");
    t.contains(empty_shard[..], "[\"count\"]=0");
    var names: u8[>..] = [];
    t.truth(list_dir(str(root, "/data"), names));
    for shard in catalog.shards { t.truth(find(names[..], str(shard.digest, ".lua")) >= 0); }
    t.equal(names.len, 3 * (64 + 5));
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let tables_text = builder_file(t, str(root, "/tables.json"));
    let document, parse_error = json::parse(tables_text[..], doc, decoded);
    guard document else { t.fail(parse_error); }
    let lang_row = json::member(document, "Languages");
    let lang_status, lang_status_ok = json::as_string(json::member(lang_row, "status"));
    t.truth(lang_status_ok);
    t.equal(lang_status, "ready");
    let lang_layout, lang_layout_ok = json::as_string(json::member(lang_row, "layout"));
    t.truth(lang_layout_ok);
    t.equal(lang_layout, "languages");
    let lang_path, lang_path_ok = json::as_string(json::member(lang_row, "path"));
    t.truth(lang_path_ok);
    t.equal(lang_path, "Data/Balance/Languages.dat");
    let lang_sha, lang_sha_ok = json::as_string(json::member(lang_row, "sha256"));
    t.truth(lang_sha_ok);
    t.equal(lang_sha, release::catalog_digest(languages_raw[..]));
    let lang_name, lang_name_ok = json::as_string(json::member(lang_row, "name"));
    t.truth(lang_name_ok);
    t.equal(lang_name, "Languages");
    let lang_key, lang_key_ok = json::as_string(json::member(lang_row, "key"));
    t.truth(lang_key_ok);
    t.equal(lang_key, "Id");
    let lang_count, lang_count_ok = json::as_i64(json::member(lang_row, "count"));
    t.truth(lang_count_ok);
    t.equal(lang_count, 2);
    let lang_digest, lang_digest_ok = json::as_string(json::member(lang_row, "digest"));
    t.truth(lang_digest_ok);
    t.equal(lang_digest, lang_ds.digest);
    var lang_fields = 0;
    let fields_node = json::member(lang_row, "fields");
    guard fields_node else { t.fail("missing Languages fields"); }
    json::each(fields_node) { node => lang_fields++; };
    t.equal(lang_fields, 8);
    let mat_row = json::member(document, "mat_table");
    let mat_layout, mat_layout_ok = json::as_string(json::member(mat_row, "layout"));
    t.truth(mat_layout_ok);
    t.equal(mat_layout, "mat_table");
    let mat_count, mat_count_ok = json::as_i64(json::member(mat_row, "count"));
    t.truth(mat_count_ok);
    t.equal(mat_count, 2);
    let empty_row = json::member(document, "Empty");
    let empty_layout, empty_layout_ok = json::as_string(json::member(empty_row, "layout"));
    t.truth(empty_layout_ok);
    t.equal(empty_layout, "empty");
    var empty_fields = 0;
    let empty_fields_node = json::member(empty_row, "fields");
    guard empty_fields_node else { t.fail("missing Empty fields"); }
    json::each(empty_fields_node) { node => empty_fields++; };
    t.equal(empty_fields, 0);
    let unknown_row = json::member(document, "Unknown");
    let unknown_status, unknown_status_ok = json::as_string(json::member(unknown_row, "status"));
    t.truth(unknown_status_ok);
    t.equal(unknown_status, "unknown");
    let unknown_reason, unknown_reason_ok = json::as_string(json::member(unknown_row, "reason"));
    t.truth(unknown_reason_ok);
    t.equal(unknown_reason, "_UnknownLayoutError: ");
    let unknown_size, unknown_size_ok = json::as_i64(json::member(unknown_row, "size"));
    t.truth(unknown_size_ok);
    t.equal(unknown_size, 3);
    let badmat_row = json::member(document, "BadMat");
    let badmat_status, badmat_status_ok = json::as_string(json::member(badmat_row, "status"));
    t.truth(badmat_status_ok);
    t.equal(badmat_status, "error");
    let badmat_reason, badmat_reason_ok = json::as_string(json::member(badmat_row, "reason"));
    t.truth(badmat_reason_ok);
    t.equal(badmat_reason, "ValueError: Truncated mat_table header");
    let badmat_layout, badmat_layout_ok = json::as_string(json::member(badmat_row, "layout"));
    t.truth(badmat_layout_ok);
    t.equal(badmat_layout, "mat_table");
    t.is_none(json::member(badmat_row, "name"), "name");
    let unreadable_row = json::member(document, "Unreadable");
    let unreadable_status, unreadable_status_ok = json::as_string(json::member(unreadable_row, "status"));
    t.truth(unreadable_status_ok);
    t.equal(unreadable_status, "error");
    let unreadable_reason, unreadable_reason_ok = json::as_string(json::member(unreadable_row, "reason"));
    t.truth(unreadable_reason_ok);
    t.contains(unreadable_reason, "OSError: Specified file 'Data/Unreadable.dat' can not be found");
    t.is_none(json::member(unreadable_row, "sha256"), "sha256");
    let missing_row = json::member(document, "Missing");
    let missing_status, missing_status_ok = json::as_string(json::member(missing_row, "status"));
    t.truth(missing_status_ok);
    t.equal(missing_status, "absent");
    let missing_path, missing_path_text = json::as_string(json::member(missing_row, "path"));
    t.truth(!missing_path_text);
    t.is_none(json::member(missing_row, "sha256"), "sha256");
}

fn test_builder_decodes_known_tables_and_writes_outputs(t: Test&) {
    let root = t.sandbox();
    let ballistic_raw = ballistic_dat();
    let village_raw = int_pairs_dat([5, 5, 0, 0, -16843010], [10, 20, 30, 40, 50]);
    let gold_raw = int_pairs_dat([1, 1, 2], [10, 12, 20]);
    t.write_fixture(root, "Data/Balance/BallisticBounceBehaviour.dat64", ballistic_raw[..]);
    t.write_fixture(root, "Data/Balance/VillageRecruitBalancePerTier.dat64", village_raw[..]);
    t.write_fixture(root, "Data/Balance/GoldRespecPrices.dat64", gold_raw[..]);
    var entries: release::TableFile[>..] = [];
    entries.push(release::TableFile { "BallisticBounceBehaviour.dat", "Data/Balance/BallisticBounceBehaviour.dat64", true });
    entries.push(release::TableFile { "VillageRecruitBalancePerTier.dat", "Data/Balance/VillageRecruitBalancePerTier.dat64", true });
    entries.push(release::TableFile { "GoldRespecPrices.dat", "Data/Balance/GoldRespecPrices.dat64", true });
    var catalog = release::Catalog {};
    let input = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: true };
    let err = release::build_catalog_with(input, entries[..], &catalog) { path, raw, failure =>
        read_file(str(root, "/", path), raw)
    };
    t.equal(err, "");
    // The current schema for that client is not the previously audited publication layout.
    t.equal(catalog.layout_digest[..], "41f77312c67ebe43f928c2cbf92e6b5222ab9d2aca753adcc40b41685037b11e");
    let ballistic_at = outcome_at(t, &catalog, "BallisticBounceBehaviour");
    let village_at = outcome_at(t, &catalog, "VillageRecruitBalancePerTier");
    let gold_at = outcome_at(t, &catalog, "GoldRespecPrices");
    t.equal(catalog.outcomes[ballistic_at].issue, 0);
    t.equal(catalog.outcomes[village_at].issue, 0);
    t.equal(catalog.outcomes[gold_at].issue, 0);
    let ballistic_ds = catalog.outcomes[ballistic_at].dataset;
    let village_ds = catalog.outcomes[village_at].dataset;
    let gold_ds = catalog.outcomes[gold_at].dataset;
    t.equal(ballistic_ds.name, "BallisticBounceBehaviour");
    t.equal(ballistic_ds.count, 2);
    t.equal(ballistic_ds.key, "Id");
    t.equal(village_ds.name, "VillageRecruitBalancePerTier");
    t.equal(village_ds.count, 5);
    t.equal(village_ds.key, "Id");
    t.equal(gold_ds.name, "GoldRespecPrices");
    t.equal(gold_ds.count, 3);
    t.equal(gold_ds.key, "Level");
    let ballistic_shard = shard_text(&catalog, ballistic_ds.digest);
    t.contains(ballistic_shard[..], "[\"fields\"]={\"Id\",\"Unknown0\",\"Unknown1\",\"Unknown2\",\"Flag0\",\"Unknown3\",\"Flag1\"}");
    t.contains(ballistic_shard[..], "[\"types\"]={\"ref|string\",\"float\",\"float\",\"int\",\"bool\",\"int\",\"bool\"}");
    t.contains(ballistic_shard[..], "{\"IdA\",0.0,1.5,42,true,0,false}");
    t.contains(ballistic_shard[..], "{\"IdB\",-2.5,0.0,nil,false,-1,true}");
    let village_shard = shard_text(&catalog, village_ds.digest);
    t.contains(village_shard[..], "{5,10}");
    t.contains(village_shard[..], "{nil,50}");
    t.contains(village_shard[..], "[\"unindexed\"]={[\"5\"]={0,1},[\"0\"]={2,3},[\"\"]={4}}");
    let five_rows = release::unindexed_rows(&catalog, "VillageRecruitBalancePerTier", "5");
    t.equal(five_rows.len, 2);
    t.equal(five_rows[0], 0);
    t.equal(five_rows[1], 1);
    let zero_rows = release::unindexed_rows(&catalog, "VillageRecruitBalancePerTier", "0");
    t.equal(zero_rows.len, 2);
    t.equal(zero_rows[0], 2);
    t.equal(zero_rows[1], 3);
    let blank_rows = release::unindexed_rows(&catalog, "VillageRecruitBalancePerTier", "");
    t.equal(blank_rows.len, 1);
    t.equal(blank_rows[0], 4);
    let gold_shard = shard_text(&catalog, gold_ds.digest);
    t.contains(gold_shard[..], "[\"key\"]=\"Level\"");
    t.contains(gold_shard[..], "[\"unindexed\"]={[\"1\"]={0,1}}");
    let tables_text = builder_file(t, str(root, "/tables.json"));
    t.truth(ends_with(tables_text[..], "\n"));
    t.contains(tables_text[..], "\"unindexed\": {\n      \"5\": [\n        0,\n        1\n      ],\n      \"0\": [\n        2,\n        3\n      ],\n      \"\": [\n        4\n      ]\n    },\n    \"status\": \"ready\"");
    var none = release::Manifest {};
    t.equal(builder_file(t, str(root, "/catalog.lua")), release::manifest(&catalog, &none));
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let document, parse_error = json::parse(tables_text[..], doc, decoded);
    guard document else { t.fail(parse_error); }
    let ballistic_row = json::member(document, "BallisticBounceBehaviour");
    let ballistic_path, path_ok = json::as_string(json::member(ballistic_row, "path"));
    t.truth(path_ok);
    t.equal(ballistic_path, "Data/Balance/BallisticBounceBehaviour.dat64");
    let ballistic_status, status_ok = json::as_string(json::member(ballistic_row, "status"));
    t.truth(status_ok);
    t.equal(ballistic_status, "ready");
    t.is_some(json::member(ballistic_row, "fields"), "fields");
    t.is_none(json::member(ballistic_row, "layout"), "layout");
    let gold_row = json::member(document, "GoldRespecPrices");
    let gold_key, key_ok = json::as_string(json::member(gold_row, "key"));
    t.truth(key_ok);
    t.equal(gold_key, "Level");
    let exact = t.sandbox();
    let exact_empty_raw = empty_marker();
    t.write_fixture(exact, "Empty.dat", exact_empty_raw[..]);
    var exact_entries: release::TableFile[>..] = [];
    exact_entries.push(release::TableFile { "Empty.dat", "Empty.dat", false });
    exact_entries.push(release::TableFile { "Missing.dat", "", true });
    var exact_catalog = release::Catalog {};
    let exact_input = release::BuildInput { root: exact, output: exact, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: true };
    let exact_err = release::build_catalog_with(exact_input, exact_entries[..], &exact_catalog) { path, raw, failure =>
        read_file(str(exact, "/", path), raw)
    };
    t.equal(exact_err, "");
    let exact_empty_at = outcome_at(t, &exact_catalog, "Empty");
    let exact_empty_ds = exact_catalog.outcomes[exact_empty_at].dataset;
    t.equal(builder_file(t, str(exact, "/data/", exact_empty_ds.digest, ".lua")), embed_file("fixtures/catalog-empty.lua"));
    var expected_json: u8[>..] = [];
    expected_json.append("{\n  \"Empty\": {\n    \"path\": \"Empty.dat\",\n    \"sha256\": \"");
    expected_json.append(release::catalog_digest(exact_empty_raw[..]));
    expected_json.append("\",\n    \"layout\": \"empty\",\n    \"fields\": [],\n    \"name\": \"Empty\",\n    \"digest\": \"");
    expected_json.append(exact_empty_ds.digest);
    expected_json.append("\",\n    \"count\": 0,\n    \"key\": \"\",\n    \"build\": \"1.0.0.4.3\",\n    \"status\": \"ready\"\n  },\n  \"Missing\": {\n    \"path\": null,\n    \"status\": \"absent\"\n  }\n}\n");
    t.equal(builder_file(t, str(exact, "/tables.json")), expected_json);
    var exact_none = release::Manifest {};
    t.equal(builder_file(t, str(exact, "/catalog.lua")), release::manifest(&exact_catalog, &exact_none));
}

fn test_late_decode_failure_discards_only_the_incomplete_table(t: Test&) {
    let root = t.sandbox();
    let empty_raw = empty_marker();
    t.write_fixture(root, "Empty.dat", empty_raw[..]);
    let count = 16384;
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, (count + 1) as u32);
    for i in count {
        binary::write_u64le(raw, i as u64);
        binary::write_u64le(raw, i as u64);
    }
    binary::write_u64le(raw, (count - 1) as u64);
    binary::write_u64le(raw, (count - 1) as u64);
    binary::write_u32le(raw, 0);
    binary::write_u32le(raw, 0);
    t.write_fixture(root, "Data/mat_table.dat", raw[..]);
    let probe_expected: const u8[:][] = [];
    var probe = release::Catalog {};
    release::init(&probe, str(root, "/probe"), "1.0.0.4.3", 196608, probe_expected[..], "");
    var parsed = formats::MatTable {};
    let parsed_ok = formats::parse_mat_table(raw[..], parsed);
    t.truth(!parsed_ok);
    t.equal(parsed.error, "Unordered mat_table pair keys");
    t.equal(parsed.records.len, count);
    var probe_arena: u8[>..]            = [];
    var probe_cells: release::Cell[>..] = [];
    release::mat_cells(parsed, probe_arena, probe_cells);
    let probe_fields: const u8[:][] = ["Section", "Key", "Unknown0", "Offset", "Words"];
    let probe_types:  const u8[:][] = ["uint", "ulong", "ulong", "uint", "ref|list|ushort"];
    var probe_ds = release::Dataset {};
    let probe_err = release::add_rows(&probe, "mat_table", probe_fields[..], probe_types[..], "", probe_cells[..], parsed.records.len + 1, &probe_ds);
    t.contains(probe_err, "decoded row count differs from the DAT header");
    t.truth(probe.shards.len > 1);
    var entries: release::TableFile[>..] = [];
    entries.push(release::TableFile { "Empty.dat", "Empty.dat", false });
    entries.push(release::TableFile { "mat_table.dat", "Data/mat_table.dat", false });
    var catalog = release::Catalog {};
    let input = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: true };
    let err = release::build_catalog_with(input, entries[..], &catalog) { path, raw, failure =>
        read_file(str(root, "/", path), raw)
    };
    t.equal(err, "");
    let empty_at = outcome_at(t, &catalog, "Empty");
    let mat_at = outcome_at(t, &catalog, "mat_table");
    t.equal(catalog.outcomes[empty_at].issue, 0);
    t.equal(catalog.outcomes[mat_at].issue, 3);
    let empty_digest = catalog.outcomes[empty_at].dataset.digest;
    t.equal(catalog.shards.len, 1);
    t.equal(catalog.shards[0].digest, empty_digest);
    var names: u8[>..] = [];
    t.truth(list_dir(str(root, "/data"), names));
    t.equal(names, str(empty_digest, ".lua\n"));
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let tables_text = builder_file(t, str(root, "/tables.json"));
    let document, parse_error = json::parse(tables_text[..], doc, decoded);
    guard document else { t.fail(parse_error); }
    let mat_row = json::member(document, "mat_table");
    let mat_status, status_ok = json::as_string(json::member(mat_row, "status"));
    t.truth(status_ok);
    t.equal(mat_status, "error");
    let mat_reason, reason_ok = json::as_string(json::member(mat_row, "reason"));
    t.truth(reason_ok);
    t.equal(mat_reason, "ValueError: Unordered mat_table pair keys");
    let mat_layout, layout_ok = json::as_string(json::member(mat_row, "layout"));
    t.truth(layout_ok);
    t.equal(mat_layout, "mat_table");
    t.is_some(json::member(mat_row, "fields"), "fields");
    t.is_none(json::member(mat_row, "name"), "name");
    t.is_none(json::member(mat_row, "digest"), "digest");
    let mat_path, path_ok = json::as_string(json::member(mat_row, "path"));
    t.truth(path_ok);
    t.equal(mat_path, "Data/mat_table.dat");
    let mat_sha, sha_ok = json::as_string(json::member(mat_row, "sha256"));
    t.truth(sha_ok);
    t.equal(mat_sha, release::catalog_digest(raw[..]));
    let empty_row = json::member(document, "Empty");
    let empty_status, empty_status_ok = json::as_string(json::member(empty_row, "status"));
    t.truth(empty_status_ok);
    t.equal(empty_status, "ready");
    let empty_row_digest, empty_digest_ok = json::as_string(json::member(empty_row, "digest"));
    t.truth(empty_digest_ok);
    t.equal(empty_row_digest, empty_digest);
}
