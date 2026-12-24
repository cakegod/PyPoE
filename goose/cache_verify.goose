import std;
import os;
import json;
import dictionary;
import storage from "./storage";
import game from "./game";

struct CacheRequest {
    game_id:   i64              = 2,
    patch:     const u8[:]      = "",
    directory: const u8[:]      = "",
    tables:    const u8[:][>..] = [],
}

fn default_cache(id: i64) -> const u8[:] {
    return if id == 2 { ".cache/pypoe2" } else { ".cache/pypoe" };
}

fn shell_argument(value: u8[:]) -> u8[>..] {
    if value.len > 0 && (all(value) { c =>
        digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || contains("_@%+=:,./-", c)
    }) { return str(value); }
    return quoted(value);
}

fn cache_command(request: CacheRequest&, verify: bool) -> u8[>..] {
    var cmd = str("pypoe build ", if verify { "verify" } else { "download" }, " --patch ", request.patch);
    if request.game_id == 1 { cmd.append(" --game 1"); }
    if request.directory.len > 0 && absolute_path(request.directory) != absolute_path(default_cache(request.game_id)) {
        format(cmd, " --cache-dir ", shell_argument(request.directory));
    }
    for table in request.tables {
        if starts_with(table, "-") { format(cmd, " ", shell_argument(str("--table=", table))); }
        else { format(cmd, " --table ", shell_argument(table)); }
    }
    return cmd;
}

fn verified_file(root: u8[:], files: json::Node&, path: u8[:]) -> bool {
    let entry = json::member(files, path);
    let size, ok = json::as_i64(json::member(entry, "size"));
    let expected, valid = json::as_string(json::member(entry, "sha256"));
    if !ok || size < 0 || !valid || expected.len != 64 { return false; }
    var digest: u8[32] = [0; 32];
    return file_sha256(terminated(str(root, "/", path)), digest[..], size) != 0 && expected == hex_digest(digest);
}

// Materialize the lookup strings once. Ranges retain the fallback order of
// each logical table without re-reading the bundle index for each selection.
root struct CachePaths {
    data:  u8[>..]          = [],
    paths: const u8[:][>..] = [],
    ends:  i64[>..]         = [],
}

fn add_table(paths: CachePaths&, game_id: i64, raw: u8[:]) -> bool {
    var path: u8[>..] = [];
    format_replaced(path, raw, "\\", "/");
    if !storage::safe(path) { return false; }
    var name = path[..];
    for suffix in [".datc64", ".dat64", ".dat"] {
        if ends_with(name, suffix) { name = name[..name.len - suffix.len]; break; }
    }
    let candidates = game::candidates(str(name, ".dat"), path, game_id, "English", game_id == 2);
    for candidate in candidates {
        let start = paths.data.len;
        paths.data.append(candidate);
        paths.paths.push(paths.data[start..]);
    }
    paths.ends.push(paths.paths.len);
    return true;
}

fn check_cache(root: u8[:], request: CacheRequest&) -> i64 {
    var body: u8[>..] = [];
    if !read_file(str(root, "/manifest.json"), body) { return 0; }
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let manifest, err = json::parse(body, nodes, decoded);
    guard manifest else { return 0; }
    if field(manifest, "patch") != request.patch || !json_object(json::member(manifest, "tables")) { return 0; }
    let files = json::member(manifest, "files");
    guard files else { return 0; }
    if !verified_file(root, files, "Bundles2/_.index.bin") { return 0; }

    var plan = CachePaths {};
    var index = storage::Index {};
    var scan = storage::DirectoryScan { request.game_id };
    var bundles: bool[>..] = [];
    if select_bundles(root, request, plan, index, scan, bundles) == 0 { return 0; }
    var count = 1;
    for needed, i in bundles {
        if !needed { continue; }
        let name = index.bundle_name(i);
        if name.len == 0 || !verified_file(root, files, str("Bundles2/", name, ".bundle.bin")) { return 0; }
        count++;
    }
    return count;
}

fn select_bundles(root: u8[:], request: CacheRequest&, plan: CachePaths&, index: storage::Index&, scan: storage::DirectoryScan&, bundles: bool[>..]&) -> i64 {
    let full = request.tables.len == 0;
    if full {
        // Hash-only entries have no directory listing. Check the installed
        // layouts too, then merge the actual files discovered by the index.
        for spec in game::catalog(request.game_id, request.patch) {
            if !plan.add_table(request.game_id, spec.name) { return 0; }
        }
        plan.paths.append(["Metadata/PassiveSkillGraph.psg", "Metadata/AtlasSkillGraphs/AtlasSkillGraph.psg",
            "Metadata/LeagueSkillGraphs/ChayulaTreePassiveSkillGraph.psg", "Metadata/Characters/Character.ot",
            "Metadata/Monsters/Monster.ot", "Metadata/Items/Currency/StackableCurrency.it"]);
        if !storage::index_data(root, plan.paths, index, -1, scan) { return 0; }
    } else {
        for table in request.tables { if !plan.add_table(request.game_id, table) { return 0; } }
        if !storage::index_data(root, plan.paths, index) { return 0; }
    }
    bundles.resize(index.offsets.len, false);
    var at = 0;
    var tables = 0;
    for end in plan.ends {
        var found = false;
        for path in plan.paths[at..end] {
            let number = index.bundle_number(path);
            if number < 0 { continue; }
            if number >= bundles.len { return 0; }
            bundles[number] = true;
            found = true; tables++;
            break;
        }
        if !found && !full { return 0; }
        at = end;
    }
    if full {
        for path in plan.paths[at..] {
            let number = index.bundle_number(path);
            if number >= bundles.len { return 0; }
            if number >= 0 { bundles[number] = true; }
        }
        for path in scan.paths {
            let number = index.bundle_number(path);
            if number < 0 || number >= bundles.len { return 0; }
            if ends_with(path, ".dat") || ends_with(path, ".dat64") || ends_with(path, ".datc64") { tables++; }
            bundles[number] = true;
        }
    }
    return tables;
}

fn build_patch(request: CacheRequest&) -> const u8[:] {
    if request.patch.len > 0 { return request.patch; }
    return if request.game_id == 2 { embed_file("data/default-build") } else { embed_file("data/default-build1") };
}

fn cache_root(request: CacheRequest&) -> u8[>..] {
    let directory = if request.directory.len > 0 { request.directory } else { default_cache(request.game_id) };
    return local_path(str(directory, "/", request.patch));
}

fn verify_cache(request: CacheRequest&) {
    request.patch = request.build_patch();
    let root = request.cache_root();
    let count = check_cache(root, request);
    if count == 0 {
        write_stderr(str("cache incomplete: ", root, "\nRepair this build:\n  ", cache_command(request, false), "\n"));
        exit(1);
    }
    if request.tables.len == 0 {
        write_stdout(str("cache complete: ", root, " (", count, " files)\n"));
        return;
    }
    var labels: u8[>..] = [];
    var seen = dictionary<const u8[:], bool> {};
    for name in request.tables {
        if seen.contains(name) { continue; }
        seen.insert(name, true);
        if labels.len > 0 { labels.append(", "); }
        labels.append(gem_repr(name));
    }
    write_stdout(str("selected tables verified: ", root, " (", labels, ")\n"));
}

// Only suggest a repair command when this is a versioned cache. A renamed
// directory or another language may refer to a different set of bundles.
fn unreadable_table(index: storage::Index&, root: u8[:], path: u8[:], game_id: i64, build: u8[:], language: u8[:], every: bool) {
    let bundle = index.bundle_name(index.bundle_number(path));
    var message = str("Cannot read ", path);
    if bundle.len > 0 { format(message, " from ", bundle, ".bundle.bin"); }
    message.append(". Check the local file or indexed bundle.");
    if every {
        message.append("\nFor --all, supply a complete cache or export the available tables by name.");
        if bundle.len > 0 && language == "English" && build.len > 0 && ends_with(root, str("/", build)) && file_exists(str(root, "/manifest.json")) {
            let parent = root[..root.len - build.len - 1];
            let request = CacheRequest { game_id, build, if parent.len > 0 { parent } else { "/" } };
            format(message, "\n  ", cache_command(request, true));
        }
    }
    fail(message);
}
