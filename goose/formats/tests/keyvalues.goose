import formats from "..";
import std;
import os;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";

let KEYVALUES_RULES = formats::KvRules { ".kv", "Hash\tkey", "Append\tkey" };

fn check_int<T>(t: T&, file: formats::KvFile&, section: u8[:], key: u8[:], expected: i64) {
    let value = formats::kv_scalar(file, section, key);
    t.context(str("int ", section, ".", key), value.int_value) {
        t.truth(value.kind == formats::KvScalarKind.KvInt);
        t.equal(value.int_value, expected);
    };
}

fn check_text_item<T>(t: T&, file: formats::KvFile&, section: u8[:], key: u8[:], index: i64, expected: u8[:]) {
    let value = formats::kv_item(file, section, key, index);
    t.context(str("text item ", section, ".", key), value.text) {
        t.truth(value.kind == formats::KvScalarKind.KvText);
        t.equal(value.text, expected);
    };
}

fn check_int_items<T>(t: T&, file: formats::KvFile&, section: u8[:], key: u8[:], expected: i64[:]) {
    t.equal(formats::kv_count(file, section, key), expected.len);
    for value, i in expected {
        let item = formats::kv_item(file, section, key, i);
        t.context(str("int item ", section, ".", key), item.int_value) {
            t.truth(item.kind == formats::KvScalarKind.KvInt);
            t.equal(item.int_value, value);
        };
    }
}

fn same_kv<T>(t: T&, left: formats::KvFile&, right: formats::KvFile&, message: u8[:]) {
    t.context(message, message) { t.truth(formats::kv_equal(left, right)); };
}

fn test_keyvalues_read(t: Test&) {
    var raw: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/keyvalues.kv", raw) { t.fail("missing keyvalues fixture"); }
    var file = formats::KvFile {};
    if !formats::read_kv(file, raw, "tests/unit/game/formats/fixtures", KEYVALUES_RULES) { t.fail(str("read keyvalues: ", file.error)); }
    t.equal(file.version, 2);
    t.equal(file.extends, "keyvalues_base");
    t.truth(!file.abstract);
    check_int_items(t, file, "Append", "key", [1, 2, 3]);
    check_int(t, file, "Override", "key", 42);
    check_int(t, file, "Override", "warning", 42);
    check_int(t, file, "OverrideGeneric", "key", 42);
    check_int(t, file, "OverrideGeneric", "no_warning", 42);
    check_int(t, file, "Extra", "key", -42);
    check_int(t, file, "Extra", "key_+", 42);
    check_int(t, file, "Extra", "key_-", 42);
    check_int(t, file, "Extra", "key_%", 42);
    check_int(t, file, "Extra", "key_inherited", 1337);
    check_int_items(t, file, "Hash", "key", [1, 2, 3]);
}

fn test_keyvalues_write(t: Test&) {
    var memory = formats::KvFile {};
    memory.version = 2;
    memory.extends = "";
    formats::kv_assign_int(memory, "Section1", "key", 42, KEYVALUES_RULES);
    formats::kv_assign_int(memory, "Section2", "key", 42, KEYVALUES_RULES);
    var written: u8[>..] = [];
    formats::write_kv(memory, written);
    var reread = formats::KvFile {};
    if !formats::read_kv(reread, written, "", KEYVALUES_RULES) { t.fail("read written keyvalues"); }
    var fixture_raw: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/keyvalues_write.kv", fixture_raw) { t.fail("missing write fixture"); }
    var fixture = formats::KvFile {};
    if !formats::read_kv(fixture, fixture_raw, "", KEYVALUES_RULES) { t.fail("read write fixture"); }
    same_kv(t, reread, fixture, "written keyvalues equal fixture");
}

fn test_keyvalues_merge(t: Test&) {
    var parent = formats::KvFile {};
    var child = formats::KvFile {};
    formats::kv_assign_int(parent, "Append", "key", 1, KEYVALUES_RULES);
    formats::kv_assign_int(parent, "Hash", "key", 1, KEYVALUES_RULES);
    formats::kv_assign_int(child, "Append", "key", 2, KEYVALUES_RULES);
    formats::merge_kv(child, parent, KEYVALUES_RULES);
    formats::kv_assign_int(child, "Hash", "key", 2, KEYVALUES_RULES);
    check_int_items(t, parent, "Append", "key", [1]);
    check_int_items(t, child, "Append", "key", [1, 2]);
    check_int_items(t, parent, "Hash", "key", [1]);
    check_int_items(t, child, "Hash", "key", [1, 2]);
}

fn test_keyvalues_templates(t: Test&) {
    let tmp = t.sandbox();
    for extension, i in [".ot", ".it"] {
        let rules = formats::KvRules { extension: extension };
        var source = formats::KvFile {};
        source.version = 2;
        formats::kv_assign_text(source, "Base", "tag", "b", rules);
        formats::kv_assign_text(source, "Base", "tag", "a", rules);
        formats::kv_assign_text(source, "Base", "tag", "b", rules);
        formats::kv_assign_text(source, "Mods", "enable_rarity", "Rare", rules);
        formats::kv_assign_bool(source, "Unknown", "active", false, rules);
        var bytes: u8[>..] = [];
        formats::write_kv(source, bytes);
        let relative = str("output", i);
        t.write_fixture(tmp, relative, bytes);
        let path = str(tmp, "/", relative);
        var loaded: u8[>..] = [];
        if !read_file(path, loaded) { t.fail("read object template file"); }
        var result = formats::KvFile {};
        if !formats::read_kv(result, loaded, "", rules) { t.fail("parse object template"); }
        check_text_item(t, result, "Base", "tag", 0, "b");
        check_text_item(t, result, "Base", "tag", 1, "a");
        t.equal(formats::kv_count(result, "Base", "tag"), 2);
        let active = formats::kv_scalar(result, "Unknown", "active");
        t.truth(active.kind == formats::KvScalarKind.KvBool);
        t.truth(!active.flag);
        same_kv(t, source, result, "object template content");
    }
}

fn test_keyvalues_cyclic(t: Test&) {
    let tmp = t.sandbox();
    var cyclic_raw: u8[>..] = [];
    formats::encode_utf16le("version 2\nextends \"self\"", cyclic_raw, true);
    t.write_fixture(tmp, "self.kv", cyclic_raw);
    var cyclic = formats::KvFile {};
    let accepted = formats::read_kv(cyclic, cyclic_raw, tmp, KEYVALUES_RULES);
    if accepted { t.fail("accepted cyclic parent"); }
    t.contains(cyclic.error, "Cyclic inheritance");
}

fn test_keyvalues_effective(t: Test&) {
    var raw: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/keyvalues.kv", raw) { t.fail("missing keyvalues fixture"); }
    var effective = formats::KvFile {};
    if !formats::read_kv(effective, raw, "tests/unit/game/formats/fixtures", KEYVALUES_RULES) { t.fail("read effective source"); }
    t.equal(effective.extends, "keyvalues_base");
    check_int_items(t, effective, "Append", "key", [1, 2, 3]);
    var output: u8[>..] = [];
    formats::write_kv(effective, output);
    var decoded: u8[>..] = [];
    if !formats::decode_utf16(output, decoded) { t.fail("decode effective output"); }
    t.starts_with(decoded, "version 2\nextends \"nothing\"");
    t.excludes(decoded, "keyvalues_base");
    var result = formats::KvFile {};
    if !formats::read_kv(result, output, "tests/unit/game/formats/fixtures", KEYVALUES_RULES) { t.fail("read effective output"); }
    t.equal(result.extends.len, 0);
    same_kv(t, result, effective, "effective content");
    check_int_items(t, result, "Append", "key", [1, 2, 3]);
}

fn test_keyvalues_abstract(t: Test&) {
    var abstract = formats::KvFile {};
    abstract.version = 2;
    abstract.abstract = true;
    formats::kv_assign_int(abstract, "Section", "key", 42, KEYVALUES_RULES);
    var abstract_bytes: u8[>..] = [];
    formats::write_kv(abstract, abstract_bytes);
    var abstract_text: u8[>..] = [];
    if !formats::decode_utf16(abstract_bytes, abstract_text) { t.fail("decode abstract output"); }
    t.starts_with(abstract_text, "version 2\nabstract\nextends \"nothing\"");
    var abstract_read = formats::KvFile {};
    if !formats::read_kv(abstract_read, abstract_bytes, "", KEYVALUES_RULES) { t.fail("read abstract"); }
    t.truth(abstract_read.abstract);
    t.equal(abstract_read.extends.len, 0);
    same_kv(t, abstract_read, abstract, "abstract content");
}

fn test_object_stats_effective(t: Test&) {
    let header = "version 2\nextends \"base\"\nStats\n{\n";
    var raw: u8[>..] = [];
    formats::encode_utf16le(str(header, "same = 7\nzero = 0\nfloat = -1.25\nsame = 8\ntruth = true\nfalsehood = false\nzero_float = 0.0\ntext = word\n}\n"), raw, true);
    var file = formats::KvFile {};
    var calls = 0;
    let ok = formats::read_object_stats(file, raw) { path, out =>
        calls++;
        if path == "base.ot" {
            formats::encode_utf16le("version 2\nextends \"nothing\"\nStats\n{\nsame = 90\nparent = -15\nfloat = 3.5\nparent_float = 0.125\nzero = 10\n}\n", out, true);
            true
        } else { false }
    };
    t.truth(ok);
    t.equal(calls, 1);
    var n = 0;
    formats::each_object_stat(file) { key, value =>
        if n == 0 { t.equal(key, "same"); t.equal(value.int_value, 8); }
        if n == 1 { t.equal(key, "float"); t.equal(value.float_value, -1.25); }
        if n == 2 { t.equal(key, "parent"); t.equal(value.int_value, -15); }
        if n == 3 { t.equal(key, "parent_float"); t.equal(value.float_value, 0.125); }
        n++;
    };
    t.equal(n, 4);
    var missing = formats::KvFile {};
    t.is_false(formats::read_object_stats(missing, raw) { path, out => false });
    t.contains(missing.error, "Cannot read parent base.ot");
}
