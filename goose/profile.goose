import std;
import os;

fn setting(document: u8[:], key: u8[:]) -> const u8[:] {
    var config = false;
    for raw in split(document, '\n') {
        let line = trim(raw);
        if line.len == 0 || line[0] == '#' || line[0] == ';' { continue; }
        if line[0] == '[' {
            if !ends_with(line, "]") { fail("Could not read config: malformed section."); }
            config = line == "[Config]";
            continue;
        }
        if !config { continue; }
        let name, text, ok = split_once(line, '=');
        if !ok { fail("Could not read config: expected key = value."); }
        if trim(name) != key { continue; }
        let value = trim(text);
        if value.len >= 2 && (value[0] == '"' || value[0] == '\'') && value[0] == value[value.len - 1] { return value[1..value.len - 1]; }
        return value;
    }
    return "";
}

fn language_name(name: u8[:]) -> const u8[:] {
    if name.len == 0 { return "English"; }
    let key = folded(name);
    for value in ["English", "French", "German", "Portuguese", "Russian", "Spanish", "Thai", "Simplified Chinese", "Traditional Chinese", "Korean", "Japanese"] {
        if folded(value) == key { return value; }
    }
    fail(str("Invalid language '", name, "'."));
    return "";
}

fn build_number(s: u8[:]) -> bool {
    if !contains(s, '.') { return false; }
    for part in split(s, '.') { if part.len == 0 || !(all(part) { digit(it) }) { return false; } }
    return true;
}

fn source_folder(directory: u8[:], profile: u8[:], patch: u8[:]) -> u8[>..] {
    if patch.len > 0 && !build_number(patch) { fail("Invalid patch version; expected dotted numbers."); }
    if directory.len > 0 { return local_path(directory); }
    if patch.len > 0 { return str(".cache/pypoe2/", patch); }
    var value: u8[>..] = [];
    if env("PYPOE2_DATA_DIR", value) && value.len > 0 { return local_path(value); }
    let configured = setting(profile, "poe2_data_dir");
    if configured.len > 0 { return local_path(configured); }
    let build = setting(profile, "build2");
    if build_number(build) { return str(".cache/pypoe2/", build); }
    let steam = steam_install(2);
    if steam.len > 0 { return steam; }
    fail("Provide --data-dir DIR to read local game files.");
    return str("");
}

fn steam_install(game_id: i64) -> u8[>..] {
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
    return str("");
}
