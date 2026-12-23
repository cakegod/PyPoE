import source from "../source";
import storage from "../storage";
import game from "../game";
import std;
import os;
import binary;
import testing from "../../tools/vendor/goose-test/testing";

fn write_text(t, root: u8[:], name: u8[:], text: u8[:]) {
    t.write_fixture(root, name, text);
}

fn manifest_test<T>(t: T&, root: u8[:]) {
    let path = str(root, "/manifest.json");
    let hash = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    write_text(t, root, "manifest.json", str(
        "{\"patch\":\"0.0.0\",\"files\":{",
        "\"valid\":{\"size\":20,\"sha256\":\"", hash, "\"},",
        "\"empty\":{\"size\":0,\"sha256\":\"", hash, "\"},",
        "\"negative\":{\"size\":-1,\"sha256\":\"", hash, "\"},",
        "\"boolean\":{\"size\":true,\"sha256\":\"", hash, "\"},",
        "\"fractional\":{\"size\":1.5,\"sha256\":\"", hash, "\"},",
        "\"short\":{\"size\":20,\"sha256\":\"abcd\"},",
        "\"not_text\":{\"size\":20,\"sha256\":1},",
        "\"upper\":{\"size\":20,\"sha256\":\"", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "\"}",
        "},\"tables\":{\"valid\":\"test.bundle.bin\",\"bad_bundle\":5}}",
    ));
    var arena: u8[>..] = [];
    var manifest = source::CacheManifest {};
    t.truth(source::load_manifest(path, arena, manifest));
    t.equal(manifest.present, true);
    t.equal(manifest.patch, "0.0.0");
    t.equal(manifest.files.len, 2);
    t.equal(manifest.files[0].name, "valid");
    t.equal(manifest.files[0].size, 20);
    t.equal(manifest.files[0].sha256, hash);
    t.equal(manifest.files[1].name, "empty");
    t.equal(manifest.files[1].size, 0);
    t.equal(manifest.tables.len, 1);
    t.equal(manifest.tables[0].name, "valid");
    t.equal(manifest.tables[0].target, "test.bundle.bin");
    t.equal(manifest.partial, false);

    let malformed = [
        "[]",
        "{\"patch\":\"0.0.0\",\"files\":[],\"tables\":{}}",
        "{\"patch\":\"0.0.0\",\"files\":{},\"tables\":[]}",
        "{\"patch\":\"0.0.0\",\"files\":{},\"tables\":{},\"patch\":\"0.0.0\"}",
        "{\"patch\":\"1..0\",\"files\":{},\"tables\":{}}",
        "{\"patch\":\"0.0.0\",\"files\":{},\"tables\":{},\"partial\":true,\"partial\":false}",
        "{\"patch\":\"0.0.0\",\"files\":{},\"tables\":{},\"x\":NaN}",
    ];
    for text, i in malformed {
        let name = str("bad-", i, ".json");
        let bad = str(root, "/", name);
        t.write_fixture(root, name, text);
        var bad_arena: u8[>..] = [];
        var bad_manifest = source::CacheManifest {};
        t.context("malformed", text) {
            t.equal(source::load_manifest(bad, bad_arena, bad_manifest), false);
            t.equal(bad_manifest.present, false);
        };
    }
    let truncated = str("{\"patch\":\"0.0.0\",\"files\":{\"a\":{\"size\":1,\"sha256\":\"", hash, "\"}}");
    let truncated_path = str(root, "/bad-truncated.json");
    t.write_fixture(root, "bad-truncated.json", truncated);
    var truncated_arena: u8[>..] = [];
    var truncated_manifest = source::CacheManifest {};
    t.equal(source::load_manifest(truncated_path, truncated_arena, truncated_manifest), false);
    // Invalid UTF-8 must be rejected before JSON decoding.
    let utf8 = str(root, "/bad-utf8.json");
    var raw: u8[>..] = [0xff, 0xfe];
    t.write_fixture(root, "bad-utf8.json", raw);
    var bad_arena: u8[>..] = [];
    var bad_manifest = source::CacheManifest {};
    t.equal(source::load_manifest(utf8, bad_arena, bad_manifest), false);
    // Partial is kept only when it is the boolean true.
    let partial_path = str(root, "/partial.json");
    write_text(t, root, "partial.json", "{\"patch\":\"0.0.0\",\"files\":{},\"tables\":{},\"partial\":true}");
    var partial_arena: u8[>..] = [];
    var partial_manifest = source::CacheManifest {};
    t.truth(source::load_manifest(partial_path, partial_arena, partial_manifest));
    t.equal(partial_manifest.partial, true);
}

fn pinned_test<T>(t: T&, root: u8[:]) {
    let payload = "test";
    let hash = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08";
    t.write_fixture(root, "Bundles2/_.index.bin", payload);
    write_text(t, root, "manifest.json", str(
        "{\"patch\":\"0.0.0\",\"files\":{\"Bundles2/_.index.bin\":{\"size\":4,\"sha256\":\"",
        hash,
        "\"}},\"tables\":{}}",
    ));
    let ok = source::pinned_index(root, "0.0.0");
    t.equal(ok.failed, false);
    t.equal(ok.text, hash);
    let wrong = source::pinned_index(root, "0.0.1");
    t.equal(wrong.failed, true);
    t.equal(wrong.text, "Requested build 0.0.1, cache contains 0.0.0");
    let folder = str(root, "/1.2.3");
    t.truth(make_dir(folder));
    let detected = source::client_build(folder, "");
    t.equal(detected.failed, false);
    t.equal(detected.found, true);
    t.equal(detected.text, "1.2.3");
    let mismatch = source::client_build(folder, "1.2.4");
    t.equal(mismatch.failed, true);
    t.equal(mismatch.text, "Requested build 1.2.4, folder identifies 1.2.3");
    let requested = source::client_build(folder, "1.2.3");
    t.equal(requested.text, "1.2.3");
    let unknown_root = str(root, "/unknown-root");
    t.truth(make_dir(unknown_root));
    let unknown = source::gem_source(unknown_root, "");
    t.equal(unknown.failed, true);
    t.equal(unknown.text, str("Unknown PoE 2 build in ", unknown_root, ". Specify --patch BUILD for these files."));
    write_text(t, root, "Bundles2/_.index.bin", "not the pinned index");
    let changed = source::pinned_index(root, "0.0.0");
    t.equal(changed.failed, true);
    t.equal(changed.text, "Bundle index does not match the manifest for 0.0.0");
    t.write_fixture(root, "Content.ggpk", "not the verified loose cache");
    let mixed = source::pinned_index(root, "0.0.0");
    t.equal(mixed.failed, true);
    t.equal(mixed.text, str(root, " contains both Content.ggpk and Bundles2/_.index.bin; use a separate cache"));
    // A missing manifest file is allowed; a malformed one fails closed.
    let broken = str(root, "/broken-root");
    t.truth(make_dir(broken));
    write_text(t, broken, "Bundles2/_.index.bin", payload);
    write_text(t, broken, "manifest.json", "{");
    let invalid = source::pinned_index(broken, "0.0.0");
    t.equal(invalid.failed, true);
    t.equal(invalid.text, str("Invalid patch manifest: ", broken, "/manifest.json"));
    // resolve_pinned checks the mixed archive/loose index before the manifest.
    t.write_fixture(broken, "Content.ggpk", "archive");
    var mixed_digest: u8[>..] = [];
    let mixed_first = source::resolve_pinned(broken, "0.0.0", mixed_digest);
    t.equal(mixed_first.failed, true);
    t.equal(mixed_first.text, str(broken, " contains both Content.ggpk and Bundles2/_.index.bin; use a separate cache"));
    var ok_digest: u8[>..] = [];
    let resolved = source::resolve_pinned(root, "0.0.0", ok_digest);
    t.equal(resolved.failed, true);
    // Explicit schema flags cannot override a versioned loose folder.
    let loose = str(root, "/loose-root");
    t.truth(make_dir(loose));
    let loose_build = str(loose, "/1.2.3");
    t.truth(make_dir(loose_build));
    let chosen = source::poe2_build(loose_build, "");
    t.equal(chosen.found, true);
    t.equal(chosen.text, "1.2.3");
    let rejected = source::poe2_build(loose_build, "1.2.4");
    t.equal(rejected.failed, true);
    t.equal(rejected.text, "Requested build 1.2.4, folder identifies 1.2.3");
    // A manifest overrides the folder name.
    write_text(t, loose_build, "manifest.json", "{\"patch\":\"0.5.5.10\",\"files\":{},\"tables\":{}}");
    let manifest_build = source::poe2_build(loose_build, "");
    t.equal(manifest_build.text, "0.5.5.10");
}

fn context_test<T>(t: T&, root: u8[:]) {
    var one = source::DataContext {};
    var two = source::DataContext {};
    var other = source::DataContext {};
    t.equal(source::init_context(one, root, "French", "3.30.0.9.2", 1), "");
    t.equal(source::init_context(two, root, "English", "1.0.0.4.3", 2), "");
    t.equal(source::init_context(other, root, "English", "1.0.0.1", 2), "");
    t.equal(one.language, "French");
    t.equal(two.language, "English");
    t.equal(one.id != two.id, true);
    t.equal(one.resolved, false);
    let one_error = source::resolve_specification(one);
    t.equal(one_error, "");
    t.equal(one.resolved, true);
    t.equal(two.resolved, false);
    t.equal(source::resolve_specification(two), "");
    t.equal(source::resolve_specification(other), "");
    t.equal(two.spec_build, "1.0.0.4.3");
    t.equal(other.spec_build, "1.0.0.1");
    t.equal(two.tables.len > 0, true);
    t.equal(other.tables.len > 0, true);
    t.equal(two.layout_digest != other.layout_digest, true);
    // A second resolution reuses the cached specification.
    let before = two.layout_digest;
    t.equal(source::resolve_specification(two), "");
    t.equal(two.layout_digest, before);
    var bad = source::DataContext {};
    t.contains(source::init_context(bad, root, "English", "1.0.0.1", 3), "is not a valid game");
    t.contains(source::init_context(bad, root, "English", "1..2", 2), "Invalid patch version");
    var fallback = source::DataContext {};
    t.equal(source::init_context(fallback, root, "", "", 2), "");
    t.equal(fallback.language, "English");
    // Active data context stack owns its language independently.
    t.equal(source::active_context_id(), 0);
    t.equal(source::get_language(""), "English");
    t.equal(source::get_language("German"), "German");
    source::push_data_context(one);
    t.equal(source::active_context_id(), one.id);
    t.equal(source::active_data_id(), one.id);
    t.equal(source::get_language(""), "French");
    source::push_data_context(two);
    t.equal(source::active_context_id(), two.id);
    t.equal(source::get_language(""), "English");
    source::pop_data_context();
    t.equal(source::active_context_id(), one.id);
    t.equal(source::get_language(""), "French");
    source::pop_data_context();
    t.equal(source::active_context_id(), 0);
    t.equal(source::get_language(""), "English");
    source::pop_data_context();
    t.equal(source::active_context_id(), 0);
}

fn test_wiki_data_context_uses_the_manifest_even_in_a_renamed_folder(t: Test&) {
    let root = t.sandbox();
    let folder = str(root, "/1.0.0.1");
    t.truth(make_dir(folder));
    var ctx = source::DataContext {};
    t.equal(source::init_context(ctx, folder, "English", "", 2), "");
    t.equal(source::resolve_specification(ctx), "");
    t.equal(ctx.spec_build, "1.0.0.1");
    t.equal(source::schema_fields(2, ctx.spec_build[..], "GrantedEffects", "Unknown7"), true);
    write_text(t, folder, "manifest.json", "{\"patch\":\"0.5.5.10\",\"files\":{},\"tables\":{}}");
    var legacy = source::DataContext {};
    t.equal(source::init_context(legacy, folder, "English", "", 2), "");
    t.equal(source::resolve_specification(legacy), "");
    t.equal(legacy.spec_build, "0.5.5.10");
    t.equal(source::schema_fields(2, legacy.spec_build[..], "GrantedEffects", "Unknown7"), false);
}

// -------------------------- synthetic GGPK and archive rules --------------------------

fn put_u32(out: u8[>..]&, value: i64) { binary::write_u32le(out, value as u32); }
fn put_u64(out: u8[>..]&, value: u64) { binary::write_u64le(out, value); }
fn put_i64(out: u8[>..]&, value: i64) { binary::write_i64le(out, value); }

fn utf16_name(out: u8[>..]&, name: u8[:]) {
    for c in name { out.push(c); out.push(0); }
    out.push(0); out.push(0);
}

fn put_link(out: u8[>..]&, offset: i64) {
    put_u32(out, 0);
    put_i64(out, offset);
}

fn dir_size(name: u8[:], count: i64) -> i64 { return 48 + (name.len + 1) * 2 + count * 12; }
fn file_size(name: u8[:], body: u8[:]) -> i64 { return 44 + (name.len + 1) * 2 + body.len; }

fn put_dir(out: u8[>..]&, name: u8[:], count: i64) {
    put_u32(out, dir_size(name, count));
    out.append("PDIR");
    put_u32(out, name.len + 1);
    put_u32(out, count);
    out.push_n(0, 32);
    utf16_name(out, name);
}

fn put_file(out: u8[>..]&, name: u8[:], body: u8[:]) {
    put_u32(out, file_size(name, body));
    out.append("FILE");
    put_u32(out, name.len + 1);
    out.push_n(0, 32);
    utf16_name(out, name);
    out.append(body);
}

// Builds a version 2 GGPK with Bundles2 entries and duplicate root files.
// Builds a version 2 GGPK with case-distinct duplicate names: File.txt then file.txt.
fn make_case_archive(t, root: u8[:]) {
    let root_dir = 28;
    let first_at = root_dir + dir_size("", 2);
    let second_at = first_at + file_size("File.txt", "upper");
    let total = second_at + file_size("file.txt", "lower");
    var data: u8[>..] = [];
    put_u32(data, 28); data.append("GGPK"); put_u32(data, 2); put_i64(data, root_dir); put_i64(data, total);
    put_dir(data, "", 2);
    put_link(data, first_at); put_link(data, second_at);
    put_file(data, "File.txt", "upper");
    put_file(data, "file.txt", "lower");
    if data.len != total { t.fail(str("synthetic archive size ", data.len, " != ", total)); }
    t.write_fixture(root, "Content.ggpk", data);
}

fn make_archive(t, root: u8[:], with_index: bool, with_bundle: bool, index_body: u8[:] = "loose-index", bundle_body: u8[:] = "archive-bundle", duplicate_index: bool = false) {
    let first = "first";
    let second = "second";
    let root_dir = 28;
    let bundle2 = root_dir + dir_size("", 3);
    let index_count = if with_index { if duplicate_index { 2 } else { 1 } } else { 0 };
    let bundle_entries = index_count + (if with_bundle { 1 } else { 0 });
    let dup_first = bundle2 + dir_size("Bundles2", bundle_entries) + 0;
    let dup_second = dup_first + file_size("dup.txt", first);
    var next = dup_second + file_size("dup.txt", second);
    let first_index = if duplicate_index { "first-index" } else { index_body };
    let index_at = next;
    if with_index { next += file_size("_.index.bin", first_index); }
    let second_index_at = next;
    if with_index && duplicate_index { next += file_size("_.index.bin", index_body); }
    let bundle_at = next;
    if with_bundle { next += file_size("test.bundle.bin", bundle_body); }
    let total = next;
    var data: u8[>..] = [];
    put_u32(data, 28); data.append("GGPK"); put_u32(data, 2); put_i64(data, root_dir); put_i64(data, total);
    put_dir(data, "", 3);
    put_link(data, bundle2); put_link(data, dup_first); put_link(data, dup_second);
    put_dir(data, "Bundles2", bundle_entries);
    if with_index { put_link(data, index_at); }
    if with_index && duplicate_index { put_link(data, second_index_at); }
    if with_bundle { put_link(data, bundle_at); }
    put_file(data, "dup.txt", first);
    put_file(data, "dup.txt", second);
    if with_index { put_file(data, "_.index.bin", first_index); }
    if with_index && duplicate_index { put_file(data, "_.index.bin", index_body); }
    if with_bundle { put_file(data, "test.bundle.bin", bundle_body); }
    if data.len != total { t.fail(str("synthetic archive size ", data.len, " != ", total)); }
    t.write_fixture(root, "Content.ggpk", data);
}

fn read_region(path: u8[:], region: storage::Region) -> u8[>..] {
    var bytes: u8[>..] = [];
    if region.size <= 0 || read_file(path, region.offset, region.size, bytes) != region.size { return bytes; }
    return bytes;
}

fn archive_test<T>(t: T&, base: u8[:]) {
    // Loose only.
    let loose = str(base, "/loose");
    t.truth(make_dir(loose));
    t.write_fixture(loose, "Bundles2/_.index.bin", "loose-index");
    t.write_fixture(loose, "Bundles2/test.bundle.bin", "loose-bundle");
    var region = storage::Region { 0, 0 };
    t.equal(storage::index_source(loose, region), 1);
    t.equal(region.offset, 0);
    t.equal(storage::bundle_source(loose, "test.bundle.bin", region), 1);
    t.equal(storage::bundle_source(loose, "missing.bundle.bin", region), 0);

    // Archive and loose both present: archive owns index and indexed bundles.
    let both = str(base, "/both");
    t.truth(make_dir(both));
    t.write_fixture(both, "Bundles2/_.index.bin", "loose-index");
    t.write_fixture(both, "Bundles2/test.bundle.bin", "loose-bundle");
    make_archive(t, both, true, true, "archive-index", "archive-bundle");
    let archive = str(both, "/Content.ggpk");
    t.equal(storage::index_source(both, region), 2);
    t.equal(read_region(archive, region), "archive-index");
    t.equal(storage::bundle_source(both, "test.bundle.bin", region), 2);
    t.equal(read_region(archive, region), "archive-bundle");
    t.equal(storage::bundle_source(both, "missing.bundle.bin", region), 0);

    // Archive present without an index: no loose index fallback.
    let no_index = str(base, "/no_index");
    t.truth(make_dir(no_index));
    t.write_fixture(no_index, "Bundles2/_.index.bin", "loose-index");
    t.write_fixture(no_index, "Bundles2/test.bundle.bin", "loose-bundle");
    make_archive(t, no_index, false, true);
    t.equal(storage::index_source(no_index, region), 0);
    t.equal(storage::index_present(no_index), false);
    t.equal(storage::bundle_source(no_index, "test.bundle.bin", region), 2);
    t.equal(storage::bundle_source(no_index, "missing.bundle.bin", region), 0);

    // Archive present without a bundle: no loose bundle fallback.
    let no_bundle = str(base, "/no_bundle");
    t.truth(make_dir(no_bundle));
    t.write_fixture(no_bundle, "Bundles2/test.bundle.bin", "loose-bundle");
    make_archive(t, no_bundle, true, false);
    t.equal(storage::index_source(no_bundle, region), 2);
    t.equal(storage::index_present(no_bundle), true);
    t.equal(storage::bundle_source(no_bundle, "test.bundle.bin", region), 0);

    // Duplicate GGPK entries: the last disk entry wins, as in Python.
    let dup = str(base, "/dup");
    t.truth(make_dir(dup));
    make_archive(t, dup, true, true, "second-index", "archive-bundle", true);
    let dup_path = str(dup, "/Content.ggpk");
    let duplicate_file = storage::archive_file(dup_path, "dup.txt");
    t.equal(read_region(dup_path, duplicate_file), "second");
    t.equal(storage::index_source(dup, region), 2);
    t.equal(read_region(dup_path, region), "second-index");

    // Exact case wins over a different-cased duplicate; folded lookup keeps the last entry.
    let cases = str(base, "/case_tie");
    t.truth(make_dir(cases));
    make_case_archive(t, cases);
    let case_path = str(cases, "/Content.ggpk");
    t.equal(read_region(case_path, storage::archive_file(case_path, "File.txt")), "upper");
    t.equal(read_region(case_path, storage::archive_file(case_path, "file.txt")), "lower");
    t.equal(read_region(case_path, storage::archive_file(case_path, "FILE.TXT")), "lower");

    // Empty archive still owns lookup and never falls back to loose files.
    let empty = str(base, "/empty");
    t.truth(make_dir(empty));
    t.write_fixture(empty, "Bundles2/_.index.bin", "loose-index");
    t.write_fixture(empty, "Bundles2/test.bundle.bin", "loose-bundle");
    t.write_fixture(empty, "Content.ggpk", "");
    t.equal(storage::index_source(empty, region), 0);
    t.equal(storage::bundle_source(empty, "test.bundle.bin", region), 0);

    // Local path handling checks scheme, normalization, missing directories,
    // and the Bundles2 parent normalization.
    let local = source::local_path_checked("https://example.com/cache");
    t.equal(local.failed, true);
    t.contains(local.text, "Data must be local");
    let missing = source::local_path_checked(str(loose, "/missing"));
    t.equal(missing.failed, true);
    t.contains(missing.text, "Data directory does not exist");
    var normalized = source::local_path_checked(str(loose, "/./Bundles2/../Bundles2"));
    t.equal(normalized.failed, false);
    t.equal(normalized.text, loose);
    let picked = source::local_path_checked(loose);
    t.equal(picked.failed, false);
    t.equal(picked.text, loose);
}

fn test_source_manifest(t: Test&) {
    let root = t.sandbox();
    manifest_test(t, root);
}
fn test_source_pinned_export(t: Test&) {
    let root = t.sandbox();
    pinned_test(t, root);
}
fn test_source_context(t: Test&) {
    let root = t.sandbox();
    context_test(t, root);
}
fn test_source_archive_precedence(t: Test&) {
    let base = t.sandbox();
    archive_test(t, base);
}
