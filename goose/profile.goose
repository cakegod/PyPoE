import std;
import os;

fn valid_language(name: u8[:]) -> bool {
    if name.len == 0 { return true; }
    let key = folded(trim(name));
    for option in split(preferences()[0].choices, ", ") { if folded(option) == key { return true; } }
    return false;
}

fn language_name(name: u8[:]) -> const u8[:] {
    if name.len == 0 { return "English"; }
    let key = folded(trim(name));
    for option in split(preferences()[0].choices, ", ") { if folded(option) == key { return option; } }
    fail(str("Invalid language '", name, "'. Choose from ", preferences()[0].choices, "."));
    return "";
}

fn build_number(s: u8[:]) -> bool {
    if !contains(s, '.') { return false; }
    for part in split(s, '.') { if part.len == 0 || !(all(part) { digit(it) }) { return false; } }
    return true;
}

fn source_folder(directory: u8[:], profile: Profile&, patch: u8[:], optional: bool = false) -> u8[>..] {
    if patch.len > 0 && !build_number(patch) { fail("Invalid patch version; expected dotted numbers."); }
    if directory.len > 0 { return local_path(directory); }
    if patch.len > 0 {
        let path = str(".cache/pypoe2/", patch);
        if !is_dir(str(path, "/Data/Balance")) && !file_exists(str(path, "/Bundles2/_.index.bin")) {
            fail(str("Patch ", patch, " not found in .cache/pypoe2. Run: pypoe build download --patch ", patch, " (or use --data-dir DIR for a custom cache)."));
        }
        return path;
    }
    var value: u8[>..] = [];
    if env("PYPOE2_DATA_DIR", value) && value.len > 0 { return local_path(value); }
    let configured = setting(profile, "poe2_data_dir");
    if configured.len > 0 { return local_path(configured); }
    let build = setting(profile, "build2");
    if build_number(build) { return str(".cache/pypoe2/", build); }
    return default_source(optional);
}

fn default_source(optional: bool) -> u8[>..] {
    let cached = str(".cache/pypoe2/", embed_file("../.cache/goose/default-build"));
    if is_dir(str(cached, "/Data/Balance")) || file_exists(str(cached, "/Bundles2/_.index.bin")) { return cached; }
    return steam_install(2, optional);
}

fn steam_install(game_id: i64, optional: bool = false) -> u8[>..] {
    let client = if game_id == 1 { "Path of Exile" } else { "Path of Exile 2" };
    fn candidate(library: u8[:]) -> u8[>..] {
        let folder = str(library, "/steamapps/common/", client);
        if file_exists(str(folder, "/Bundles2/_.index.bin")) || file_exists(str(folder, "/Content.ggpk")) || file_exists(str(folder, "/Data/Balance/BaseItemTypes.datc64")) {
            return folder;
        }
        return str("");
    }
    for prefix in ["~/.local/share/Steam", "~/.steam/steam", "~/.var/app/com.valvesoftware.Steam/.local/share/Steam"] {
        let root = local_path(prefix);
        let direct = candidate(root);
        if direct.len > 0 { return direct; }
        var folders: u8[>..] = [];
        if !read_file(str(root, "/steamapps/libraryfolders.vdf"), folders) { continue; }
        for line in split(folders, '\n') {
            let fields = split(line, '"');
            if fields.len < 5 || fields[1] != "path" || !starts_with(fields[3], "/") { continue; }
            let other = candidate(fields[3]);
            if other.len > 0 { return other; }
        }
    }
    if optional { return str(""); }
    if game_id == 1 { fail("Provide --data-dir DIR to read local game files."); }
    fail(str("No local PoE 2 data found. Run: pypoe build download --patch ", embed_file("../.cache/goose/default-build"),
        "\nOr use --data-dir DIR with a patch or game directory containing Bundles2 or extracted Data."));
    return str("");
}
