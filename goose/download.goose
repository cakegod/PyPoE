import source from "./source";
import os;
import binary;
import dictionary;
import std;
import json;
import storage from "./storage";

extern fn fetch_https(url: const u8[:], path: const u8[:], buffer: u8[:], limit: i64) -> i64;
extern fn staging_path(out: u8[:]) -> i32;

fn needs_download(root: u8[:]) -> bool {
    if is_dir(str(root, "/Data/Balance")) { return false; }
    if !file_exists(str(root, "/Bundles2/_.index.bin")) { return true; }
    let path = str(root, "/manifest.json");
    if !file_exists(path) { return false; }
    var data: u8[>..] = [];
    var manifest = source::CacheManifest {};
    if !source::load_manifest(path, data, manifest) || manifest.partial || manifest.tables.len == 0 { return true; }
    for file in manifest.files {
        if !bundle_path_ok(file.name) || !file_exists(str(root, "/", file.name)) { return true; }
    }
    return false;
}

fn workspace_build(value: u8[:]) -> bool {
    return value.len <= 64 && source::valid_patch(value);
}

fn bundle_path_ok(name: u8[:]) -> bool {
    return storage::safe(name) && (all(name) { c => digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || contains("._-/ ", c) });
}

extern fn cache_lock(path: const u8[:]) -> i32;
extern fn cache_directory(path: const u8[:]) -> i32;

fn feed_patch(game_id: i64, data: u8[:]) -> u8[>..] {
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(data, nodes, decoded);
    let games = json::member(root, "games");
    guard games else { return str(""); }
    let patch = field(games, if game_id == 2 { "poe2" } else { "poe1" });
    return if workspace_build(patch) { str(patch) } else { str("") };
}

fn current_patch(game_id: i64) -> u8[>..] {
    var data: u8[65536] = [0; 65536];
    let n = fetch_https(terminated("https://data.exiledata.dev/current.json"), terminated(""), data, data.len);
    if n <= 0 { fail("Cannot reach the version service. Try --patch BUILD."); }
    let patch = feed_patch(game_id, data[..n]);
    if patch.len == 0 { fail("Invalid version. Try --patch BUILD."); }
    return patch;
}

fn bundle_url(game_id: i64, patch: u8[:], name: u8[:]) -> u8[>..] {
    if !workspace_build(patch) || !bundle_path_ok(name) { fail("Invalid build or bundle path."); }
    var url = str(if game_id == 2 { "https://patch-poe2.poecdn.com/" } else { "https://patch.poecdn.com/" }, patch, "/Bundles2/");
    format_replaced(url, name, " ", "%20");
    return url;
}

fn fetch_part(path: u8[:], request: CacheRequest&, name: u8[:], remaining: i64&, expected: i64) -> i64 {
    let url = bundle_url(request.game_id, request.patch, name);
    var unused: u8[>..] = [];
    let size = fetch_https(terminated(url), terminated(path), unused, if remaining < 536870912 { remaining } else { 536870912 });
    if size <= 0 { fail(str("Download failed: ", name, ". Run the command again to retry.")); }
    remaining -= size;
    var bundle = storage::Bundle {};
    if !storage::open_bundle(path, storage::Region { 0, size }, bundle) || bundle.offsets[bundle.offsets.len - 1] != size || (expected > 0 && bundle.total != expected) { fail(str("Invalid bundle: ", name)); }
    if name != "_.index.bin" {
        var start = 0;
        while start < bundle.total {
            var bytes: u8[>..] = [];
            let count = min(bundle.total - start, bundle.size * 4);
            if !storage::read_span(path, bundle, start, count, bytes) { fail(str("Unreadable bundle: ", name)); }
            start += count;
        }
    }
    return size;
}

fn stage_root(target: u8[:]) -> u8[>..] {
    if begin_tables(terminated(target), 1) == 0 { fail("Cannot stage download."); }
    var path: u8[4096] = [0; 4096];
    let len = staging_path(path);
    if len <= 0 { fail("Cannot find staging folder."); }
    return str(path[..len]);
}

fn artwork_download(game_id: u8[:], patch: u8[:], name: u8[:], target: u8[:]) {
    if (game_id != "1" && game_id != "2") || !ends_with(name, ".bundle.bin") { fail("Invalid artwork request."); }
    check_output(target);
    let stage = stage_root(target);
    let path = str(stage, "/bundle");
    var request = CacheRequest { if game_id == "1" { 1 } else { 2 }, patch };
    var remaining = 536870912;
    let size = fetch_part(path, request, name, remaining, 0);
    if publish_new(terminated(path), terminated(target)) != 0 { fail("Cannot save artwork bundle."); }
    cleanup_tables();
}

fn cache_path(root: u8[:], name: u8[:]) -> u8[>..] {
    if !bundle_path_ok(name) { fail("Invalid bundle path."); }
    let path = str(root, "/Bundles2/", name);
    for c, i in path { if c == '/' && i > root.len && cache_directory(terminated(path[..i])) == 0 { fail("Unsafe or unavailable bundle folder."); } }
    return path;
}

fn file_entry(out: u8[>..]&, key: u8[:], size: i64, digest: u8[:]) {
    if out[out.len - 1] != '{' { out.push(','); }
    json::format_string(out, key);
    format(out, ":{\"size\":", size, ",\"sha256\":\"", digest, "\"}");
}

// Only the index decides which bundles satisfy a table. Retain prior selections
// only for the identical index, never just because the patch label matches.
fn download_build(target: u8[:], request: CacheRequest&, force: bool, fresh: bool) {
    if !workspace_build(request.patch) { fail("Invalid patch."); }
    if fresh { check_output(target); }
    let stage = stage_root(target);
    let parent = if target.len == request.patch.len { "." } else { target[..target.len - request.patch.len - 1] };
    let lock = cache_lock(terminated(if parent.len > 0 { parent } else { "/" }));
    if lock < 0 { fail("Cache busy or unavailable."); }
    defer dat_close(lock);
    let existing = is_dir(target);
    if fresh && existing { fail("Build already exists."); }
    if existing && (cache_directory(terminated(target)) == 0 || file_exists(str(target, "/Content.ggpk"))) { fail("Use a separate download cache."); }
    let manifest = str(target, "/manifest.json");
    var body:    u8[>..]         = [];
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    if existing && file_exists(manifest) && !read_file(manifest, body) { fail("Cannot read manifest."); }
    let old, err = json::parse(body, nodes, decoded);
    let files = json::member(old, "files");
    let tables = json::member(old, "tables");
    let partial, flag = json::as_bool(json::member(old, "partial"));
    if old && field(old, "patch") != request.patch { fail("Build does not match cache manifest."); }
    let key = "Bundles2/_.index.bin";
    let previous, valid = json::as_string(json::member(json::member(files, key), "sha256"));
    let cached = !force && files && verified_file(target, files, key);
    let root = if cached { target } else { stage[..] };
    let path = cache_path(root, "_.index.bin");
    var remaining = 2147483648;
    let old_size, ok = json::as_i64(json::member(json::member(files, key), "size"));
    let size = if cached { old_size } else { fetch_part(path, request, "_.index.bin", remaining, 0) };
    let digest = if cached { str(previous) } else { index_digest(path) };
    let same = valid && previous == digest;
    var plan = CachePaths {};
    var index = storage::Index {};
    var scan = storage::DirectoryScan { request.game_id };
    var bundles: bool[>..] = [];
    if select_bundles(root, request, plan, index, scan, bundles) == 0 { fail("Cannot resolve requested tables in the bundle index."); }
    var out = str("{\"patch\":\"", request.patch, "\",\"files\":{");
    file_entry(out, key, size, digest);
    let selected = request.tables.len > 0;
    var changed = !cached;
    var included = dictionary<const u8[:], bool> {};
    var keys:         u8[>..]  = [];
    var replacements: i64[>..] = [];
    // Fresh CLI downloads publish a partial checkpoint after each verified
    // file. Forced replacements and the browser's new installs stay staged.
    let checkpoint = !fresh && !force && (!existing || (same && partial));
    if checkpoint && cache_directory(terminated(target)) == 0 { fail("Cannot create cache."); }
    if checkpoint && !cached && !rename_file(path, cache_path(target, "_.index.bin")) { fail("Cannot install index."); }
    fn save_partial() {
        if !write_file_atomic(manifest, str(out, "},\"tables\":{},\"partial\":true}")) { fail("Cannot save download checkpoint."); }
    }
    if checkpoint && !cached { save_partial(); }
    for needed, i in bundles {
        if !needed { continue; }
        let base = index.bundle_name(i);
        if !bundle_path_ok(base) { fail("Invalid bundle name."); }
        let name = str(base, ".bundle.bin");
        let start = keys.len;
        format(keys, "Bundles2/", name);
        let relative = keys[start..];
        if !included.insert(relative, true) { fail("Duplicate bundle."); }
        if same && !force && files && verified_file(target, files, relative) {
            let entry = json::member(files, relative);
            let bytes, known = json::as_i64(json::member(entry, "size"));
            let hash, found = json::as_string(json::member(entry, "sha256"));
            file_entry(out, relative, bytes, hash);
            continue;
        }
        let dest = cache_path(stage, name);
        let expected = binary::u32le(index.names, index.offsets[i] + 4 + base.len);
        let bytes = fetch_part(dest, request, name, remaining, expected);
        file_entry(out, relative, bytes, index_digest(dest));
        changed = true;
        if checkpoint {
            if !rename_file(dest, cache_path(target, name)) { fail("Cannot install bundle."); }
            save_partial();
        } else { replacements.push(i); }
    }
    if !changed && (selected || !partial) && json_object(tables) { cleanup_tables(); return; }
    if same && selected && files {
        json::each(files) { entry =>
            let bytes, known = json::as_i64(json::member(entry, "size"));
            let hash = field(entry, "sha256");
            if known && bytes > 0 && source::valid_sha256(hash) && starts_with(entry.key, "Bundles2/") && ends_with(entry.key, ".bundle.bin") && bundle_path_ok(entry.key) && !included.contains(entry.key) {
                file_entry(out, entry.key, bytes, hash);
            }
        };
    }
    out.append("},\"tables\":{");
    var seen = dictionary<const u8[:], bool> {};
    fn table_entry(table: const u8[:], bundle: u8[:]) {
        if !seen.insert(table, true) { return; }
        if out[out.len - 1] != '{' { out.push(','); }
        json::format_string(out, table);
        out.push(':'); json::format_string(out, bundle);
    }
    var at = 0;
    for end in plan.ends {
        for table in plan.paths[at..end] {
            let number = index.bundle_number(table);
            if number >= 0 { table_entry(table, str(index.bundle_name(number), ".bundle.bin")); break; }
        }
        at = end;
    }
    for table in scan.paths {
        if ends_with(table, ".datc64") || ends_with(table, ".dat64") || ends_with(table, ".dat") { table_entry(table, str(index.bundle_name(index.bundle_number(table)), ".bundle.bin")); }
    }
    if same && selected && tables {
        json::each(tables) { entry =>
            let name, found = json::as_string(entry);
            if found && bundle_path_ok(name) && ends_with(name, ".bundle.bin") { table_entry(entry.key, name); }
        };
    }
    out.append(if selected && (!same || partial) { "},\"partial\":true}" } else { "}}" });
    if !existing && !checkpoint {
        if !write_file(str(stage, "/manifest.json"), out) || finish_tables() == 0 { fail("Cannot install new build."); }
        return;
    }
    if !checkpoint {
        for number in replacements {
            let name = str(index.bundle_name(number), ".bundle.bin");
            if !rename_file(cache_path(stage, name), cache_path(target, name)) { fail("Cannot publish bundle."); }
        }
        if !cached && !rename_file(path, cache_path(target, "_.index.bin")) { fail("Cannot replace index."); }
    }
    if !write_file_atomic(manifest, out) { fail("Cannot save manifest."); }
    cleanup_tables();
}
