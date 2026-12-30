import source from "../source";
import game from "../game";
import std;
import os;
import testing;
import .installation_helpers;

fn standalone_client_is_found_with_default_schema(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    t.fixture("Content.ggpk", "", Scratch.At { root });
    t.equal(source::poe1_installation(root[..], "", "", ALL), root);
    t.equal(source::poe1_installation("", root[..], "", GARENA), root);
    t.equal(source::poe1_installation("", "", "", GGG), "");
}

fn steam_uses_extra_libraries_and_skips_empty_installs(t: Test&) {
    let base = t.temp_dir("", Scratch.Fresh);
    let steam = str(base, "/Steam");
    let library = str(base, "/My Games");
    let client = "steamapps/common/Path of Exile";
    t.temp_dir("Steam/steamapps/common/Path of Exile", Scratch.At { base });
    t.temp_dir("My Games/steamapps/common/Path of Exile/Bundles2", Scratch.At { base });
    t.fixture("steamapps/libraryfolders.vdf", str("\"1\"\n{\n\t\"path\"\t\"", library, "\"\n}\n"), Scratch.At { steam });
    t.fixture(str(client, "/Bundles2/_.index.bin"), "index", Scratch.At { library });
    let expected = str(library, "/", client);
    t.equal(source::poe1_installation("", "", steam[..], ALL), expected);
    t.equal(source::poe1_installation("", "", steam[..], GGG), "");
}

fn malformed_steam_configuration_is_ignored(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    t.check(make_dir(str(root, "/steamapps")));
    var bad: u8[1] = [0xff];
    t.fixture("steamapps/libraryfolders.vdf", bad[..], Scratch.At { root });
    var arena:     u8[>..]          = [];
    var libraries: const u8[:][>..] = [];
    source::steam_libraries(root[..], arena, libraries);
    t.equal(libraries.len, 1);
    t.equal(libraries[0], root);
}

fn texture_fallback_requires_the_same_game_and_exact_bundle_index(t: Test&) {
    let base = t.temp_dir("", Scratch.Fresh);
    let root = str(base, "/build");
    let steam = str(base, "/Steam");
    let game = str(steam, "/steamapps/common/Path of Exile 2");
    t.temp_dir("build/Bundles2", Scratch.At { base });
    t.temp_dir("Steam/steamapps/common/Path of Exile 2/Bundles2", Scratch.At { base });
    t.fixture("Bundles2/_.index.bin", "selected build", Scratch.At { root });
    t.fixture("Bundles2/_.index.bin", "selected build", Scratch.At { game });
    let digest = source::sha256_hex("selected build");
    t.equal(source::matching_steam_client(root[..], 2, digest[..], steam[..]), game);
    t.equal(source::matching_steam_client(root[..], 1, digest[..], steam[..]), "");
    t.equal(source::matching_steam_client(game[..], 2, digest[..], steam[..]), "");
    t.fixture("Bundles2/_.index.bin", "another build!", Scratch.At { game });
    t.equal(source::matching_steam_client(root[..], 2, digest[..], steam[..]), "");
}
