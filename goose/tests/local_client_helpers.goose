import std;
import binary;
import json;
import os;
import fixtures_dat from "./fixtures_dat";
import runner from "./runner";
import testing;
import process;
import client_test from "./client_test";

let build = "1.0.0.2.8";
fn put_table(s, root: u8[:], name: u8[:], f: Fake&) {
    fake_finish(f);
    s.install(str(root, "/Data/Balance/", name, ".datc64"), f.data);
}
fn pair(f: Fake&, a: u8[:], b: u8[:]) {
    let i = f.count;
    fake_row(f); fake_text(f, i, 0, a); fake_text(f, i, 8, b);
    if f.width == 52 { for offset in [16, 24, 36, 44] { fake_text(f, i, offset, ""); } }
}
fn base(f: Fake&, key: u8[:], kind: i64, label: u8[:], level: i64 = 1) {
    let i = f.count;
    fake_row(f);
    fake_text(f, i, 0, str("Metadata/Items/Test/", key)); fake_ref(f, i, 8, kind);
    fake_int(f, i, 24, 1); fake_int(f, i, 28, if kind == 0 { 2 } else { 1 });
    fake_text(f, i, 32, label); fake_text(f, i, 40, "Metadata/Test"); fake_int(f, i, 48, level);
    for j in 8 { f.data[4 + i * f.width + 52 + j] = 0xfe; }
    fake_text(f, i, 160, "");
}
fn index_bytes() -> u8[>..] {
    var data: u8[>..] = [];
    put(data, 1); put(data, 4); data.append("test"); put(data, 12); put(data, 1);
    data.push_n(0, 16); put(data, 12); put(data, 1);
    binary::write_u64le(data, 0x07e47507b4a92e53);
    data.push_n(0, 12); bundle(data, "\0", false);
    var raw: u8[>..] = [];
    bundle(raw, data);
    return raw;
}
fn client(s, path: u8[:], item: u8[:] = "Relique d'urne", gem: u8[:] = "Gemme brute", extra: u8[:] = "", indexed: bool = true) {
    var f = Fake {};
    fake_init(f, 150); pair(f, "Relic", "Relics"); pair(f, "UncutSkillGemStackable", "Uncut Skill Gems");
    s.put_table(path, "ItemClasses", f);
    fake_init(f, 0); s.put_table(path, "SkillGems", f);
    for i in 2 {
        let folder = if i == 0 { "" } else { "French/" };
        fake_init(f, 365);
        base(f, "Urn", 0, if i == 0 { "Urn Relic" } else { item });
        base(f, "Gem", 1, if i == 0 { "Uncut Skill Gem" } else { gem });
        if i == 1 && extra.len != 0 { base(f, "Urn2", 0, extra, 8); base(f, "Gem2", 1, extra); }
        s.put_table(path, str(folder, "BaseItemTypes"), f);
        fake_init(f, 52);
        pair(f, "SkillGemBlueText", if i == 0 { "Grants a level {0} gem." } else { "Confère une gemme de niveau {0}." });
        pair(f, "ItemDescriptionUncutSkillGem", if i == 0 { "Choose a skill." } else { "Choisissez une compétence." });
        s.put_table(path, str(folder, "ClientStrings"), f);
    }
    var it: u8[>..] = [255, 254];
    for c in "version 1\nextends \"nothing\"\n" { it.push(c); it.push(0); }
    s.install(str(path, "/Metadata/Test.it"), it);
    if indexed { s.install(str(path, "/Bundles2/_.index.bin"), index_bytes()); }
}
fn exact<T>(s: T&, cmd: u8[:], expected: u8[:]) {
    let out, err = s.run(cmd);
    if (out != expected || err.len > 0) { abort(str(cmd, ": ", out, err)); }
}
fn label(node: json::Node?, key: u8[:], expected: u8[:]) {
    let value, ok = json::as_string(json::member(node, key));
    if !ok || value != expected { abort(str("expected ", key, " = ", expected, ", got ", value)); }
}
fn inspect_name(report: u8[:], name: u8[:]) {
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(report, doc, decoded);
    guard root else { abort(err); }
    label(root, "language", "French"); label(root, "patch", build);
    let tables = json::member(json::member(root, "source"), "tables");
    let rows = json::member(tables, "BaseItemTypes.dat64");
    guard rows else { abort("no inspected base items"); }
    label(json::member(rows.first, "fields"), "Name", name);
}
fn client_text(data: u8[:], wanted: u8[:]) {
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(data, doc, decoded);
    guard root else { abort(err); }
    let rows = json::member(root.first, "data");
    guard rows else { abort("missing ClientStrings"); }
    label(rows.first, "Text", wanted);
}
fn strings(s, folder: u8[:], text: u8[:]) {
    var f = Fake {};
    fake_init(f, 52); pair(f, "Test", text);
    s.put_table(build, str(folder, "ClientStrings"), f);
}

// A non-finite numeric value must fail even though "NaN" is a valid text ID.
fn float_data(list: bool, last: u32) -> u8[>..] {
    var data: u8[>..] = [];
    put(data, 2);
    if list {
        for offset in [18, 22] {
            binary::write_u64le(data, 8); data.push_n(0, 16);
            binary::write_u64le(data, 1); binary::write_u64le(data, offset as u64); data.push_n(0, 32);
        }
        data.push_n(0xbb, 8);
        data.append("N\0a\0N\0\0\0\0\0");
        binary::write_f32le(data, 1.25); binary::write_u32le(data, last);
    } else {
        data.push_n(0, 16); put(data, 1); binary::write_f32le(data, 1.25);
        data.push_n(0, 16); put(data, 2); binary::write_u32le(data, last);
        data.push_n(0xbb, 8);
    }
    return data;
}
fn truncated<T>(s: T&, opts: u8[:]) {
    let dir = s.folder();
    let data = float_data(true, 0x40200000);
    s.install("Data/Balance/SurgeEffects.datc64", data[..data.len - 1]);
    let err = s.failure(str("table|export|SurgeEffects|--data-dir|.|--patch|", build, opts), 1, "Cannot decode");

    has(err, "SurgeEffects"); absent(str(dir, "/out")); lacks(entries(dir), ".part"); lacks(entries(dir), ".pypoe-");
}
