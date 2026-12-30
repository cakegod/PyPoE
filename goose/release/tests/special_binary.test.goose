import release from "..";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import binary;
import std;
import process;
import testing;
import .special_binary_helpers;

fn special_binary_roundtrip(t: Test&) {
    var lua: const u8[:] = "";
    for executable in ["lua5.1", "luajit", "lua", "texlua"] {
        let status, _, _ = t.command([executable, "-v"], ProcessOptions {}, Exit.Raw);
        if status == 0 { lua = executable; break; }
    }
    if lua.len == 0 { t.omit(Omit.Skip, "requires a Lua interpreter for the packaged Scribunto reader"); }
    let root = t.temp_dir("", Scratch.Fresh);
    let language = special_lang(); let mat = special_mat();
    t.fixture("Data/Balance/languages.dat", language, Scratch.At { root });
    t.fixture("Data/mat_table.dat", mat, Scratch.At { root });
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
    t.fixture("catalog.lua", release::manifest(catalog, previous), Scratch.At { root });
    let script = t.path(Base.Repo, "goose/release/tests/fixtures/special_binary.lua");
    let reader = t.path(Base.Repo, "pypoe/wiki/poe2/site/PyPoE.lua");
    let inverse = t.path(Base.Repo, "tests/integration/wiki_special_binary.lua");
    let _, _, _ = t.command([lua, script[..], reader[..], root[..], inverse[..]], ProcessOptions {});
    var encoded: u8[>..] = [];
    t.check(read_file(str(root, "/languages.bin"), encoded));
    t.equal(encoded[..], language[..]);
    var pairs: u8[>..] = []; var spans: u8[>..] = []; var words: u8[>..] = [];
    t.check(read_file(str(root, "/mat_pairs.bin"), pairs));
    t.check(read_file(str(root, "/mat_spans.bin"), spans));
    t.check(read_file(str(root, "/mat_words.bin"), words));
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
