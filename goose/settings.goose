import std;
import os;

struct Preference { key: const u8[:], initial: const u8[:], choices: const u8[:], label: const u8[:], legacy: const u8[:] }

fn preferences() -> Preference[11] {
    return [
        Preference { "language", "English", "English, French, German, Portuguese, Russian, Spanish, Thai, Simplified Chinese, Traditional Chinese, Korean, Japanese", "Language for game data", "language" },
        Preference { "poe2_data_dir", "", "path", "PoE 2 game or downloaded build folder", "folder2" },
        Preference { "ggpk_path", "", "path", "PoE 1 game folder", "folder1" },
        Preference { "distributor", "ALL", "GGG, STEAM, GARENA, INTERNATIONAL, ALL", "Where to look for an installed PoE 1 client", "" },
        Preference { "theme", "wraeclast", "wraeclast, contrast", "TUI color theme", "theme" },
        Preference { "icons", "nerd", "nerd, unicode, minimal", "TUI icon set", "icons" },
        Preference { "artwork_bundles", "local", "local, download", "TUI artwork bundle downloads", "artwork_bundles" },
        Preference { "game", "2", "1, 2", "Last selected game", "game" },
        Preference { "recent", "", "", "Recent TUI resources", "recent" },
        Preference { "build1", "", "", "Saved PoE 1 build", "build1" },
        Preference { "build2", "", "", "Saved PoE 2 build", "build2" },
    ];
}

fn absolute_path(value: u8[:]) -> u8[>..] {
    let path = local_path(value);
    if starts_with(path, "/") { return str(path); }
    var cwd: u8[4096] = [0; 4096];
    let len = working_directory(cwd);
    if len < 0 { fail("Cannot determine current directory."); }
    return local_path(str(cwd[..len], "/", path));
}

fn normalized(pref: Preference, raw: u8[:]) -> u8[>..], bool {
    let value = trim(raw);
    if contains(value, '\n') || contains(value, '\r') || contains(value, 0) { return str("Expected a single value for ", pref.key, "."), false; }
    if pref.choices.len == 0 { return str(value), true; }
    if pref.choices == "path" {
        if value.len == 0 { return str(""), true; }
        let path = absolute_path(value);
        if !is_dir(path) { return str("Folder not found for ", pref.key, ": ", path), false; }
        return path, true;
    }
    let lower = folded(value);
    for option, i in split(pref.choices, ", ") {
        if folded(option) == lower { return str(option), true; }
        if pref.key == "distributor" {
            if lower == ["1", "2", "4", "3", "7"][i] || lower == str("distributor.", folded(option)) { return str(option), true; }
            if lower == "default" || lower == "distributor.default" { return str("ALL"), true; }
        }
    }
    return str("Invalid ", pref.key, " '", raw, "'. Choose from ", pref.choices, "."), false;
}

struct Saved { value: const u8[:] = "", line: i64 = -1, comment: const u8[:] = "" }
struct Profile {
    saved:   Saved[11] = [Saved {}; 11],
    old:     Saved[11] = [Saved {}; 11],
    section: i64       = -1,
}

fn profile_values(document: u8[:], path: u8[:]) -> Profile {
    var profile = Profile {};
    var section: const u8[:] = document[..0];
    let prefs = preferences();
    fn bad() { fail(str("Could not read config ", path, ": invalid settings file.\nUse --config PATH to select another file.")); }
    if contains(document, 0) { bad(); }
    var legacy = false;
    for raw, i in split(document, '\n') {
        let line = trim(raw);
        if line.len == 0 || line[0] == '#' || line[0] == ';' { continue; }
        if line[0] == '[' {
            let header, comment, more = split_once(line, '#');
            let name = trim(header);
            if name.len < 3 || !ends_with(name, "]") { bad(); }
            section = name;
            if name == "[Config]" { if profile.section >= 0 { bad(); } profile.section = i; }
            if name == "[Terminal]" { if legacy { bad(); } legacy = true; }
            continue;
        }
        let name, text, ok = split_once(line, '=');
        if !ok || trim(name).len == 0 { bad(); }
        if section != "[Config]" && section != "[Terminal]" { continue; }
        for pref, n in prefs {
            if trim(name) != (if section == "[Config]" { pref.key } else { pref.legacy }) { continue; }
            let raw_value = trim(text);
            var value = raw_value;
            var comment = raw_value[..0];
            if raw_value.len > 0 && (raw_value[0] == '"' || raw_value[0] == 39) {
                let body, after, end = split_once(raw_value[1..], raw_value[0]);
                if !end || (trim(after).len > 0 && !starts_with(trim(after), "#")) { bad(); }
                value = body; comment = after;
            } else {
                let body, after, end = split_once(raw_value, '#');
                value = trim(body);
                if end { comment = raw_value[value.len..]; }
            }
            let saved = Saved { value, i, comment };
            if section == "[Config]" {
                if profile.saved[n].line >= 0 { bad(); }
                profile.saved[n] = saved;
            } else {
                if profile.old[n].line >= 0 { bad(); }
                profile.old[n] = saved;
            }
        }
    }
    for pref, i in prefs {
        if profile.saved[i].value.len > 0 || profile.old[i].value.len == 0 { continue; }
        if pref.key == "build1" || pref.key == "build2" {
            let folder = if pref.key == "build1" { 2 } else { 1 };
            if profile.old[folder].value.len == 0 || profile.saved[folder].value != profile.old[folder].value { continue; }
        }
        profile.saved[i].value = profile.old[i].value;
    }
    return profile;
}

fn load_profile(file: u8[:], document: u8[>..]&) -> Profile {
    let path = absolute_path(if file.len > 0 { file } else { "~/.PyPoE/exporter.conf" });
    if is_dir(path) || (file_exists(path) && !read_file(path, document)) {
        fail(str("Could not read config ", path, ".\nUse --config PATH to select another file."));
    }
    return profile_values(document, path);
}

fn setting(profile: Profile&, key: u8[:]) -> const u8[:] {
    for pref, i in preferences() { if pref.key == key { return profile.saved[i].value; } }
    return "";
}

fn write_setting(out: u8[>..]&, key: u8[:], value: u8[:], comment: u8[:]) {
    format(out, key, " = ");
    if value.len == 0 || contains(value, '#') || contains(value, ',') || value[0] == 39 || value[0] == '"' {
        if contains(value, '"') && contains(value, 39) { fail(str("Cannot quote value for ", key)); }
        let quote: u8 = if contains(value, '"') { 39 } else { '"' };
        out.push(quote); out.append(value); out.push(quote);
    } else { out.append(value); }
    out.append(comment);
    out.push('\n');
}

extern fn profile_target(path: const u8[:], out: u8[:]) -> i64;

fn save_profile(path: u8[:], document: u8[:], profile: Profile&, selected: i64, value: u8[:], clear: bool) {
    var out: u8[>..] = [];
    let prefs = preferences();
    let pref = prefs[selected];
    var stale: const u8[:] = "";
    if pref.choices == "path" {
        let old, ok = normalized(pref, profile.saved[selected].value);
        if clear || !ok || value.len == 0 || old != value { stale = if pref.key == "ggpk_path" { "build1" } else { "build2" }; }
    }
    fn insert_values() {
        for p, j in prefs {
            if p.key == stale || profile.saved[j].line >= 0 { continue; }
            if j == selected { if !clear { write_setting(out, p.key, value, ""); } }
            else if profile.saved[j].value.len > 0 { write_setting(out, p.key, profile.saved[j].value, profile.old[j].comment); }
        }
    }
    let lines = split(document, '\n');
    for line, i in lines {
        if i + 1 == lines.len && line.len == 0 { break; }
        var keep = true;
        for p, j in prefs {
            if i == profile.old[j].line { keep = false; break; }
            let entry = profile.saved[j];
            if i != entry.line { continue; }
            if p.key == stale { keep = false; }
            else if j == selected {
                keep = false;
                if !clear { write_setting(out, p.key, value, entry.comment); }
            } else if profile.old[j].line >= 0 && entry.value.len > 0 {
                keep = false; write_setting(out, p.key, entry.value, entry.comment);
            }
            break;
        }
        if keep { out.append(line); out.push('\n'); }
        if i == profile.section { insert_values(); }
    }
    if profile.section < 0 { out.append("[Config]\n"); insert_values(); }
    var buffer: u8[4096] = [0; 4096];
    let len = profile_target(terminated(path), buffer);
    if len < 0 { fail(str("Cannot resolve config path ", path)); }
    let dest = if len == 0 { path } else { buffer[..len] };
    for c, i in dest { if c == '/' && i > 0 && !make_dir(dest[..i]) { fail("Cannot create settings folder."); } }
    if !write_file_atomic(dest, out) { fail(str("Cannot save config ", path)); }
}

fn config_command(args: const u8[:][:], file: u8[:]) {
    let prefs = preferences();
    let action = if args.len > 0 { args[0] } else { "" };
    let show = action == "show";
    let clear = action == "unset";
    if !show && !clear && action != "set" && action != "get" { usage("config", "Expected show, get, set or unset"); }
    if args.len != (if show { 1 } else if action == "set" { 3 } else { 2 }) { usage("config", "Invalid number of arguments"); }
    if !show && !(any(prefs) { it.key == args[1] }) {
        var choices: Choice[>..] = [];
        var names:   u8[>..]     = [];
        for pref, i in prefs {
            if i > 0 { names.append(", "); }
            let start = names.len;
            format(names, "'", pref.key, "'");
            choices.push(Choice { names[start..], i, pref.key });
        }
        let hint = suggestion(choices, args[1]);
        if hint.len > 0 {
            write_stderr(str("pypoe config ", action, ": invalid KEY: '", args[1], "'\n", trim(hint), "\n"));
            exit(2);
        }
        usage(str("config ", action), str("argument KEY: invalid choice: '", args[1], "' (choose from ", names, ")"));
    }
    let path = absolute_path(if file.len > 0 { file } else { "~/.PyPoE/exporter.conf" });
    var document: u8[>..] = [];
    let profile = load_profile(path, document);
    let exists = file_exists(path);
    if show { print("Config file: ", path, if exists { "" } else { " (using defaults)" }, "\n"); }
    for pref, i in prefs {
        if !show && args[1] != pref.key { continue; }
        let entry = profile.saved[i];
        let saved = entry.line >= 0 || entry.value.len > 0;
        if clear && !saved { print(pref.key, " already uses its default."); return; }
        let raw = if action == "set" { args[2] } else if clear || !saved { pref.initial } else { entry.value };
        let value, ok = normalized(pref, raw);
        let display = if value.len == 0 { "(auto)" } else { value[..] };
        if show {
            let padding = "              ";
            let field = str("  ", pref.key, padding[..max(0, 14 - pref.key.len)], " ");
            if ok { print(field, display, if saved { " [saved]" } else { " [default]" }, "  — ", pref.label); }
            else {
                print(field, value);
                let opt = if file.len == 0 { str("") } else { str(" --config ", quoted(path)) };
                print("  Reset with pypoe", opt, " config unset ", pref.key);
            }
            continue;
        }
        if !ok { fail(value); }
        if action == "get" { print(value); return; }
        save_profile(path, document, profile, i, value, clear);
        if clear { print("Restored ", pref.key, " to ", display, "."); }
        else { print("Saved ", pref.key, " = ", value); }
        return;
    }
    if show { print("\nRun pypoe config set --help for accepted values."); }
}
