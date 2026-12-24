import source from "./source";
import os;
import std;
import json;
import storage from "./storage";

extern fn fetch_https(url: const u8[:], path: const u8[:], buffer: u8[:], limit: i64) -> i64;
extern fn staging_path(out: u8[:]) -> i32;

fn workspace_build(value: u8[:]) -> bool {
    return value.len <= 64 && source::valid_patch(value);
}

fn bundle_path_ok(name: u8[:]) -> bool {
    return storage::safe(name) && (all(name) { c => digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || contains("._-/", c) });
}

fn current_patch() -> u8[>..] {
    var data: u8[65536] = [0; 65536];
    let n = fetch_https(terminated("https://data.exiledata.dev/current.json"), terminated(""), data, data.len);
    if n <= 0 { fail("Cannot reach the version service."); }
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(data[..n], nodes, decoded);
    let games = json::member(root, "games");
    guard games else { fail("Missing game versions."); return str(""); }
    let patch = field(games, "poe2");
    if !workspace_build(patch) { fail("Invalid version."); }
    return str(patch);
}

fn fetch_part(root: u8[:], patch: u8[:], name: u8[:], manifest: u8[>..]&, remaining: i64&) {
    if !bundle_path_ok(name) { fail("Invalid bundle path."); }
    let path = str(root, "/Bundles2/", name);
    for c, i in path { if c == '/' && i > 0 && !make_dir(path[..i]) { fail("Cannot create build directory."); } }
    let url = str("https://patch-poe2.poecdn.com/", patch, "/Bundles2/", name);
    var unused: u8[>..] = [];
    let size = fetch_https(terminated(url), terminated(path), unused, if remaining < 536870912 { remaining } else { 536870912 });
    if size <= 0 { fail(str("Download failed: ", name)); }
    remaining -= size;
    var bundle = storage::Bundle {};
    if !storage::open_bundle(path, storage::Region { 0, size }, bundle) || bundle.offsets[bundle.offsets.len - 1] != size { fail(str("Invalid bundle: ", name)); }
    if name != "_.index.bin" {
        var start = 0;
        while start < bundle.total {
            var bytes: u8[>..] = [];
            let count = min(bundle.total - start, bundle.size * 4);
            if !storage::read_span(path, bundle, start, count, bytes) { fail(str("Unreadable bundle: ", name)); }
            start += count;
        }
        manifest.push(',');
    }
    format(manifest, "\"Bundles2/", name, "\":{\"size\":", size, ",\"sha256\":\"", index_digest(path), "\"}");
}

fn install_build(patch: u8[:]) {
    let target = str(default_cache(2), "/", patch);
    check_output(target);
    if begin_tables(terminated(target), 1) == 0 { fail("Cannot stage a new build."); }
    var path: u8[4096] = [0; 4096];
    let len = staging_path(path);
    if len <= 0 { fail("Cannot find staging folder."); }
    let root = path[..len];
    var manifest = str("{\"patch\":\"", patch, "\",\"files\":{");
    var remaining = 2147483648;
    fetch_part(root, patch, "_.index.bin", manifest, remaining);
    var request = CacheRequest { 2, patch };
    var plan = CachePaths {};
    var index = storage::Index {};
    var scan = storage::DirectoryScan { 2 };
    var bundles: bool[>..] = [];
    if select_bundles(root, request, plan, index, scan, bundles) == 0 { fail("No readable game tables."); }
    for needed, i in bundles {
        if !needed { continue; }
        let name = index.bundle_name(i);
        if name.len == 0 { fail("Invalid bundle name."); }
        fetch_part(root, patch, str(name, ".bundle.bin"), manifest, remaining);
    }
    manifest.append("},\"tables\":{");
    var first = true;
    for table in scan.paths {
        if !ends_with(table, ".datc64") && !ends_with(table, ".dat64") && !ends_with(table, ".dat") { continue; }
        if !first { manifest.push(','); }
        first = false;
        json::format_string(manifest, table);
        format(manifest, ":\"", index.bundle_name(index.bundle_number(table)), ".bundle.bin\"");
    }
    manifest.append("}}");
    if first || !write_file(str(root, "/manifest.json"), manifest) || check_cache(root, request) == 0 { fail("Build verification failed."); }
    if finish_tables() == 0 { fail("Cannot install build without replacing files."); }
}

fn installed(build: u8[:]) -> bool {
    if !workspace_build(build) { return false; }
    let prefix = str(default_cache(2), "/", build);
    return file_exists(str(prefix, "/Bundles2/_.index.bin")) || file_exists(str(prefix, "/Data/Balance/BaseItemTypes.datc64"));
}

fn workspace(action: u8[:]) {
    let pref = str(default_cache(2), "/.workspace");
    if action == "list" {
        var saved: u8[>..] = [];
        if read_file(pref, 0, 65, saved) <= 0 || !installed(saved) { saved.clear(); }
        var out = str("{\"saved\":\"", saved, "\",\"builds\":[");
        var entries: u8[>..] = [];
        if list_dir(default_cache(2), entries) {
            for name in split(entries[..], '\n') {
                if !installed(name) { continue; }
                if out[out.len - 1] != '[' { out.push(','); }
                browser_string(out, name);
            }
        }
        out.append("]}"); write_stdout(out); return;
    }
    if action == "forget" {
        if file_exists(pref) && !delete_file(pref) { fail("Cannot clear build preference."); }
        print("true"); return;
    }
    if action == "latest" { print("\"", current_patch(), "\""); return; }
    let command, build, found = split_once(action, '/');
    if !found || !workspace_build(build) { fail("Invalid build."); }
    if command == "install" { install_build(build); print("true"); return; }
    if !installed(build) { fail("Not installed."); }
    if command == "save" {
        if !write_file_atomic(pref, build) { fail("Cannot save build preference."); }
        print("true"); return;
    }
    if command != "open" { fail("Unknown action."); }
    var out = str("{\"local\":true");
    browser_local(out, str(default_cache(2), "/", build), build, "");
    out.push('}'); write_stdout(out);
}
