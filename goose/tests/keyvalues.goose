import formats from "../formats";
import std;
import os;

let KEYVALUES_RULES = formats::KvRules { ".kv", "Hash\tkey", "Append\tkey" };

fn contains_text(haystack: u8[:], needle: u8[:]) -> bool {
    return find(haystack, needle) >= 0;
}

fn check_int(file: formats::KvFile&, section: u8[:], key: u8[:], expected: i64) {
    let value = formats::kv_scalar(file, section, key);
    if value.kind != formats::KvScalarKind.KvInt || value.int_value != expected { abort(str("int ", section, ".", key)); }
}

fn check_text_item(file: formats::KvFile&, section: u8[:], key: u8[:], index: i64, expected: u8[:]) {
    let value = formats::kv_item(file, section, key, index);
    if value.kind != formats::KvScalarKind.KvText || value.text != expected { abort(str("text item ", section, ".", key)); }
}

fn check_int_items(file: formats::KvFile&, section: u8[:], key: u8[:], expected: i64[:]) {
    if formats::kv_count(file, section, key) != expected.len { abort(str("item count ", section, ".", key)); }
    for value, i in expected {
        let item = formats::kv_item(file, section, key, i);
        if item.kind != formats::KvScalarKind.KvInt || item.int_value != value { abort(str("int item ", section, ".", key)); }
    }
}

fn temp_dir() -> u8[>..] {
    make_dir(".cache");
    make_dir(".cache/goose");
    make_dir(".cache/goose/tmp-formats");
    return str(".cache/goose/tmp-formats");
}

fn main() {
    var raw: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/keyvalues.kv", raw) { abort("missing keyvalues fixture"); }
    var file = formats::KvFile {};
    if !formats::read_kv(file, raw, "tests/unit/game/formats/fixtures", KEYVALUES_RULES) { print(file.error); abort("read keyvalues"); }
    if file.version != 2 || file.extends != "keyvalues_base" || file.abstract { abort("keyvalues header"); }
    check_int_items(file, "Append", "key", [1, 2, 3]);
    check_int(file, "Override", "key", 42);
    check_int(file, "Override", "warning", 42);
    check_int(file, "OverrideGeneric", "key", 42);
    check_int(file, "OverrideGeneric", "no_warning", 42);
    check_int(file, "Extra", "key", -42);
    check_int(file, "Extra", "key_+", 42);
    check_int(file, "Extra", "key_-", 42);
    check_int(file, "Extra", "key_%", 42);
    check_int(file, "Extra", "key_inherited", 1337);
    check_int_items(file, "Hash", "key", [1, 2, 3]);

    var memory = formats::KvFile {};
    memory.version = 2;
    memory.extends = "";
    formats::kv_assign_int(memory, "Section1", "key", 42, KEYVALUES_RULES);
    formats::kv_assign_int(memory, "Section2", "key", 42, KEYVALUES_RULES);
    var written: u8[>..] = [];
    formats::write_kv(memory, written);
    var reread = formats::KvFile {};
    if !formats::read_kv(reread, written, "", KEYVALUES_RULES) { abort("read written keyvalues"); }
    var fixture_raw: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/keyvalues_write.kv", fixture_raw) { abort("missing write fixture"); }
    var fixture = formats::KvFile {};
    if !formats::read_kv(fixture, fixture_raw, "", KEYVALUES_RULES) { abort("read write fixture"); }
    if !formats::kv_equal(reread, fixture) { abort("written keyvalues equal fixture"); }

    var parent = formats::KvFile {};
    var child = formats::KvFile {};
    formats::kv_assign_int(parent, "Append", "key", 1, KEYVALUES_RULES);
    formats::kv_assign_int(parent, "Hash", "key", 1, KEYVALUES_RULES);
    formats::kv_assign_int(child, "Append", "key", 2, KEYVALUES_RULES);
    formats::merge_kv(child, parent, KEYVALUES_RULES);
    formats::kv_assign_int(child, "Hash", "key", 2, KEYVALUES_RULES);
    check_int_items(parent, "Append", "key", [1]);
    check_int_items(child, "Append", "key", [1, 2]);
    check_int_items(parent, "Hash", "key", [1]);
    check_int_items(child, "Hash", "key", [1, 2]);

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
        let path = str(temp_dir(), "/output", i);
        if !write_file(path, bytes) { abort("write object template"); }
        var loaded: u8[>..] = [];
        if !read_file(path, loaded) { abort("read object template file"); }
        var result = formats::KvFile {};
        if !formats::read_kv(result, loaded, "", rules) { abort("parse object template"); }
        check_text_item(result, "Base", "tag", 0, "b");
        check_text_item(result, "Base", "tag", 1, "a");
        if formats::kv_count(result, "Base", "tag") != 2 { abort("ordered duplicate tag"); }
        let active = formats::kv_scalar(result, "Unknown", "active");
        if active.kind != formats::KvScalarKind.KvBool || active.flag { abort("boolean round trip"); }
        if !formats::kv_equal(source, result) { abort("object template content"); }
        delete_file(path);
    }

    var cyclic_raw: u8[>..] = [];
    formats::encode_utf16le("version 2\nextends \"self\"", cyclic_raw, true);
    let folder = temp_dir();
    let self_path = str(folder, "/self.kv");
    if !write_file(self_path, cyclic_raw) { abort("write cyclic fixture"); }
    var cyclic = formats::KvFile {};
    if formats::read_kv(cyclic, cyclic_raw, folder, KEYVALUES_RULES) { abort("accepted cyclic parent"); }
    if !contains_text(cyclic.error, "Cyclic inheritance") { print(cyclic.error); abort("cyclic error"); }
    delete_file(self_path);

    var effective = formats::KvFile {};
    if !formats::read_kv(effective, raw, "tests/unit/game/formats/fixtures", KEYVALUES_RULES) { abort("read effective source"); }
    if effective.extends != "keyvalues_base" { abort("effective source extends"); }
    check_int_items(effective, "Append", "key", [1, 2, 3]);
    var output: u8[>..] = [];
    formats::write_kv(effective, output);
    var decoded: u8[>..] = [];
    if !formats::decode_utf16(output, decoded) { abort("decode effective output"); }
    if !starts_with(decoded, "version 2\nextends \"nothing\"") || contains_text(decoded, "keyvalues_base") { abort("effective header"); }
    var result = formats::KvFile {};
    if !formats::read_kv(result, output, "tests/unit/game/formats/fixtures", KEYVALUES_RULES) { abort("read effective output"); }
    if result.extends.len != 0 || !formats::kv_equal(result, effective) { abort("effective content"); }
    check_int_items(result, "Append", "key", [1, 2, 3]);

    var abstract = formats::KvFile {};
    abstract.version = 2;
    abstract.abstract = true;
    formats::kv_assign_int(abstract, "Section", "key", 42, KEYVALUES_RULES);
    var abstract_bytes: u8[>..] = [];
    formats::write_kv(abstract, abstract_bytes);
    var abstract_text: u8[>..] = [];
    if !formats::decode_utf16(abstract_bytes, abstract_text) { abort("decode abstract output"); }
    if !starts_with(abstract_text, "version 2\nabstract\nextends \"nothing\"") { abort("abstract header"); }
    var abstract_read = formats::KvFile {};
    if !formats::read_kv(abstract_read, abstract_bytes, "", KEYVALUES_RULES) { abort("read abstract"); }
    if !abstract_read.abstract || abstract_read.extends.len != 0 { abort("abstract round trip"); }
    if !formats::kv_equal(abstract_read, abstract) { abort("abstract content"); }
}
