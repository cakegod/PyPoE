import std;
import os;

fn installed(game_id: i64, build: u8[:]) -> bool {
    if !workspace_build(build) { return false; }
    let prefix = str(default_cache(game_id), "/", build);
    return file_exists(str(prefix, "/manifest.json")) || file_exists(str(prefix, "/Bundles2/_.index.bin")) || file_exists(str(prefix, "/Data/Balance/BaseItemTypes.datc64"));
}

fn workspace(raw: u8[:]) {
    let game_id = if starts_with(raw, "1/") { 1 } else { 2 };
    let action = if game_id == 1 { raw[2..] } else { raw };
    let pref = str(default_cache(game_id), "/.workspace");
    if action == "list" {
        var saved: u8[>..] = [];
        if read_file(pref, 0, 65, saved) <= 0 || !installed(game_id, saved) { saved.clear(); }
        var out = str("{\"saved\":\"", saved, "\",\"builds\":[");
        var entries: u8[>..] = [];
        if list_dir(default_cache(game_id), entries) {
            for name in split(entries[..], '\n') {
                if !installed(game_id, name) { continue; }
                if out[out.len - 1] != '[' { out.push(','); }
                browser_string(out, name);
            }
        }
        out.append("]}"); write_stdout(out); return;
    }
    if game_id == 2 && action == "forget" {
        if file_exists(pref) && !delete_file(pref) { fail("Cannot clear build preference."); }
        print("true"); return;
    }
    if action == "latest" { print("\"", current_patch(game_id), "\""); return; }
    let command, args, found = split_once(action, '/');
    let build, scope, limited = split_once(args, '/');
    if !found || !workspace_build(build) { fail("Invalid build."); }
    var request = CacheRequest { game_id, build };
    if limited {
        if (command != "install" && command != "verify" && command != "repair") || scope.len == 0 || scope.len > 256 { fail("Invalid table scope."); }
        for name in split(scope, ',') {
            if name.len == 0 || !(all(name) { c => digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' }) { fail("Invalid table name."); }
            request.tables.push(name);
        }
    }
    let root = request.cache_root();
    if command == "install" { download_build(root, request, false, true); print("true"); return; }
    if !installed(game_id, build) { fail("Not installed."); }
    if command == "verify" { print(check_cache(root, request)); return; }
    if command == "repair" { download_build(root, request, false, false); print("true"); return; }
    if game_id != 2 { fail("Drafts require PoE 2."); }
    if command == "save" {
        if !write_file_atomic(pref, build) { fail("Cannot save build preference."); }
        print("true"); return;
    }
    if command != "open" { fail("Unknown action."); }
    var out = str("{\"local\":true");
    browser_local(out, str(default_cache(game_id), "/", build), build, "");
    out.push('}'); write_stdout(out);
}
