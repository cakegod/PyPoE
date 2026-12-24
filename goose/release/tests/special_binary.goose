import release from "..";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import binary;
import std;
import process from "../../../tools/vendor/goose-test/process";
import testing from "../../../tools/vendor/goose-test/testing";

fn special_lang() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 1);
    binary::write_u32le(raw, 0);
    // "Français", astral U+1F600, "fr-FR", empty short code.
    for unit in [70, 114, 97, 110, 231, 97, 105, 115, 0, 0xd83d, 0xde00, 0, 102, 114, 45, 70, 82, 0, 0] {
        binary::write_u16le(raw, unit as u16);
    }
    binary::write_u32le(raw, 1);
    binary::write_u32le(raw, 0);
    binary::write_u32le(raw, 0xffffffff);
    return raw;
}

fn special_mat() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 9007199254740991);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u64le(raw, 9007199254740992);
    binary::write_u64le(raw, 9007199254740993);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 19);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 0);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u16le(raw, 0);
    binary::write_u16le(raw, 65535);
    return raw;
}

fn test_special_binary_roundtrip(t: Test&) {
    var lua: const u8[:] = "";
    for executable in ["lua5.1", "luajit", "lua", "texlua"] {
        let status, _, _ = t.command([executable, "-v"]);
        if status == 0 { lua = executable; break; }
    }
    if lua.len == 0 { t.skip("requires a Lua interpreter for the packaged Scribunto reader"); }
    let root = t.sandbox();
    let language = special_lang(); let mat = special_mat();
    t.write_fixture(root, "Data/Balance/languages.dat", language);
    t.write_fixture(root, "Data/mat_table.dat", mat);
    let entries = [release::TableFile { "languages.dat", "Data/Balance/languages.dat", false }, release::TableFile { "mat_table.dat", "Data/mat_table.dat", false }];
    var catalog = release::Catalog {};
    let input = release::BuildInput { root: root, output: root, build: "1.0.0.4.3", game_id: 2, language: "English", indexed: true };
    let err = release::build_catalog_with(input, entries[..], catalog) { path, raw, failure =>
        read_file(str(root, "/", path), raw)
    };
    t.equal(err, "");
    t.equal(catalog.outcomes.len, 2);
    for outcome in catalog.outcomes { t.equal(outcome.issue, 0); }
    var previous = release::Manifest {};
    t.write_fixture(root, "catalog.lua", release::manifest(catalog, previous));
    let script = t.repo_path("goose/release/tests/fixtures/special_binary.lua");
    let reader = t.repo_path("pypoe/wiki/poe2/site/PyPoE.lua");
    let inverse = t.repo_path("tests/integration/wiki_special_binary.lua");
    let _, _ = t.expect([lua, script[..], reader[..], root[..], inverse[..]], ProcessOptions {});
    var encoded: u8[>..] = [];
    t.truth(read_file(str(root, "/languages.bin"), encoded));
    t.equal(encoded[..], language[..]);
    var pairs: u8[>..] = []; var spans: u8[>..] = []; var words: u8[>..] = [];
    t.truth(read_file(str(root, "/mat_pairs.bin"), pairs));
    t.truth(read_file(str(root, "/mat_spans.bin"), spans));
    t.truth(read_file(str(root, "/mat_words.bin"), words));
    var rebuilt: u8[>..] = [];
    binary::write_u32le(rebuilt, 2);
    binary::write_u32le(rebuilt, (pairs.len / 16) as u32);
    rebuilt.append(pairs);
    binary::write_u32le(rebuilt, (spans.len / 14) as u32);
    rebuilt.append(spans);
    binary::write_u32le(rebuilt, (words.len / 2) as u32);
    rebuilt.append(words);
    t.equal(rebuilt[..], mat[..]);
}
