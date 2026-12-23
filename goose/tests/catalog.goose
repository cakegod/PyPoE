import release from "../release";
import json;
import std;
import testing from "../../tools/vendor/goose-test/testing";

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
    var ds = release::Dataset {};
    let err = release::add_rows(cat, name, fields[..], types[..], "Id", data.cells[..], expected, &ds);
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
