import source from "../source";
import game from "../game";
import std;
import os;
import testing from "../../tools/vendor/goose-test/testing";

const GGG:    i64 = 1;
const STEAM:  i64 = 2;
const GARENA: i64 = 4;
const ALL:    i64 = 7;

fn test_standalone_client_is_found_with_default_schema(t: Test&) {
    let root = t.sandbox();
    t.write_fixture(root, "Content.ggpk", "");
    t.equal(source::poe1_installation(root[..], "", "", ALL), root);
    t.equal(source::poe1_installation("", root[..], "", GARENA), root);
    t.equal(source::poe1_installation("", "", "", GGG), "");
}

fn test_steam_uses_extra_libraries_and_skips_empty_installs(t: Test&) {
    let base = t.sandbox();
    let steam = str(base, "/Steam");
    let library = str(base, "/My Games");
    let client = "steamapps/common/Path of Exile";
    t.make_fixture_dir(base, "Steam/steamapps/common/Path of Exile");
    t.make_fixture_dir(base, "My Games/steamapps/common/Path of Exile/Bundles2");
    t.write_fixture(steam, "steamapps/libraryfolders.vdf", str("\"1\"\n{\n\t\"path\"\t\"", library, "\"\n}\n"));
    t.write_fixture(library, str(client, "/Bundles2/_.index.bin"), "index");
    let expected = str(library, "/", client);
    t.equal(source::poe1_installation("", "", steam[..], ALL), expected);
    t.equal(source::poe1_installation("", "", steam[..], GGG), "");
}

fn test_malformed_steam_configuration_is_ignored(t: Test&) {
    let root = t.sandbox();
    t.truth(make_dir(str(root, "/steamapps")));
    var bad: u8[1] = [0xff];
    t.write_fixture(root, "steamapps/libraryfolders.vdf", bad[..]);
    var arena:     u8[>..]          = [];
    var libraries: const u8[:][>..] = [];
    source::steam_libraries(root[..], arena, libraries);
    t.equal(libraries.len, 1);
    t.equal(libraries[0], root);
}

fn test_texture_fallback_requires_the_same_game_and_exact_bundle_index(t: Test&) {
    let base = t.sandbox();
    let root = str(base, "/build");
    let steam = str(base, "/Steam");
    let game = str(steam, "/steamapps/common/Path of Exile 2");
    t.make_fixture_dir(base, "build/Bundles2");
    t.make_fixture_dir(base, "Steam/steamapps/common/Path of Exile 2/Bundles2");
    t.write_fixture(root, "Bundles2/_.index.bin", "selected build");
    t.write_fixture(game, "Bundles2/_.index.bin", "selected build");
    let digest = source::sha256_hex("selected build");
    t.equal(source::matching_steam_client(root[..], 2, digest[..], steam[..]), game);
    t.equal(source::matching_steam_client(root[..], 1, digest[..], steam[..]), "");
    t.equal(source::matching_steam_client(game[..], 2, digest[..], steam[..]), "");
    t.write_fixture(game, "Bundles2/_.index.bin", "another build!");
    t.equal(source::matching_steam_client(root[..], 2, digest[..], steam[..]), "");
}
