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
    fail(str("Unknown game language: ", name));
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
    fail("Provide --data-dir DIR to read local game files.");
    return str("");
}
