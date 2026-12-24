namespace source;
import std;
import os;
import json;
import dictionary;
import game from "../game";

extern fn source_cwd(out: u8[:]) -> i64;

const SHA256_K = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

fn sha256_bytes(text: u8[:]) -> u8[32] {
    var h: u32[8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
        0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
    ];
    let complete = text.len / 64;
    let rest = text.len % 64;
    var padding: u8[128] = [0; 128];
    padding[..rest].copy_from(text[complete * 64..]);
    padding[rest] = 0x80;
    let final_blocks = if rest < 56 { 1 } else { 2 };
    let bitlen: u64 = (text.len as u64) * 8;
    for i in 8 { padding[final_blocks * 64 - 8 + i] = ((bitlen >> (56 - i * 8)) & 0xff) as u8; }
    var w: u32[64] = [0; 64];
    for chunk in complete + final_blocks {
        let bytes: const u8[:] = if chunk < complete { text[chunk * 64..(chunk + 1) * 64] }
            else { padding[(chunk - complete) * 64..(chunk - complete + 1) * 64] };
        for i in 16 {
            let at = i * 4;
            w[i] = ((bytes[at] as u32) << 24) | ((bytes[at + 1] as u32) << 16)
                | ((bytes[at + 2] as u32) << 8) | bytes[at + 3];
        }
        for i in 16..64 {
            let s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            let s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        var a = h[0]; var b = h[1]; var c = h[2]; var d = h[3];
        var e = h[4]; var f = h[5]; var g = h[6]; var hh = h[7];
        for i in 64 {
            let s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            let ch = (e & f) ^ (~e & g);
            let t1 = hh + s1 + ch + (SHA256_K[i] as u32) + w[i];
            let s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0 + maj;
            hh = g; g = f; f = e; e = d + t1;
            d = c; c = b; b = a; a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d;
        h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }
    var digest: u8[32] = [0; 32];
    for i in 8 {
        let v = h[i];
        digest[i * 4] = ((v >> 24) & 0xff) as u8;
        digest[i * 4 + 1] = ((v >> 16) & 0xff) as u8;
        digest[i * 4 + 2] = ((v >> 8) & 0xff) as u8;
        digest[i * 4 + 3] = (v & 0xff) as u8;
    }
    return digest;
}

fn sha256_hex(text: u8[:]) -> u8[>..] {
    let digest = sha256_bytes(text);
    let hex = "0123456789abcdef";
    var out: u8[>..] = [];
    for c in digest { out.push(hex[c / 16]); out.push(hex[c % 16]); }
    return out;
}

fn file_sha256_hex(path: u8[:], out: u8[>..]&) -> bool {
    var data: u8[>..] = [];
    if !read_file(path, data) { return false; }
    let hex = sha256_hex(data[..]);
    out.clear();
    out.append(hex);
    return true;
}

fn valid_utf8(text: u8[:]) -> bool {
    var i = 0;
    while i < text.len {
        let c: i64 = text[i];
        if c < 0x80 { i++; continue; }
        var need = 0;
        var min_code = 0;
        var cp: i64 = 0;
        if c >= 0xC2 && c <= 0xDF { need = 1; cp = c & 0x1F; min_code = 0x80; }
        else if c >= 0xE0 && c <= 0xEF { need = 2; cp = c & 0x0F; min_code = 0x800; }
        else if c >= 0xF0 && c <= 0xF4 { need = 3; cp = c & 0x07; min_code = 0x10000; }
        else { return false; }
        if i + need >= text.len { return false; }
        for j in 1..need + 1 {
            let b: i64 = text[i + j];
            if b < 0x80 || b > 0xBF { return false; }
            cp = (cp << 6) | (b & 0x3F);
        }
        if cp < min_code || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF) { return false; }
        i += need + 1;
    }
    return true;
}

fn valid_patch(value: u8[:]) -> bool {
    if value.len == 0 { return false; }
    var dots = 0;
    var digits = 0;
    for c in value {
        if c == '.' {
            if digits == 0 { return false; }
            dots++;
            digits = 0;
        } else if c >= '0' && c <= '9' {
            digits++;
        } else {
            return false;
        }
    }
    return dots > 0 && digits > 0;
}

fn valid_sha256(text: u8[:]) -> bool {
    if text.len != 64 { return false; }
    for c in text {
        if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) { return false; }
    }
    return true;
}

fn is_object(node: json::Node?) -> bool {
    guard node else { return false; }
    return match node.val { Obj => true, _ => false };
}

recursive fn unique_json(node: json::Node&) -> bool {
    match node.val {
        Obj => {
            var valid = true;
            {
                var seen = dictionary<const u8[:], bool> {};
                json::each(node) { child =>
                    if seen.get(child.key) { valid = false; }
                    else { seen.insert(child.key, true); }
                };
            }
            json::each(node) { child =>
                if !unique_json(child) { valid = false; }
            };
            return valid;
        },
        Arr => {
            var valid = true;
            json::each(node) { child => if !unique_json(child) { valid = false; } };
            return valid;
        },
        _ => { return true; },
    }
}

fn arena_text(arena: u8[>..]&, text: u8[:]) -> const u8[:] {
    let start = arena.len;
    arena.append(text);
    return arena[start..];
}

struct FileDigest { name: const u8[:] = "", size: i64 = 0, sha256: const u8[:] = "" }
struct TableDigest { name: const u8[:] = "", target: const u8[:] = "" }
root struct CacheManifest {
    present: bool             = false,
    patch:   const u8[:]      = "",
    files:   FileDigest[>..]  = [],
    tables:  TableDigest[>..] = [],
    partial: bool             = false,
}

fn clear_manifest(out: CacheManifest&) {
    out.present = false;
    out.patch = "";
    out.files.clear();
    out.tables.clear();
    out.partial = false;
}

fn load_manifest(path: u8[:], arena: u8[>..]&, out: CacheManifest&) -> bool {
    clear_manifest(out);
    var text: u8[>..] = [];
    if !read_file(path, text) { return false; }
    if !valid_utf8(text[..]) { return false; }
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text[..], nodes, decoded);
    guard root else { return false; }
    if !is_object(root) || !unique_json(root) { return false; }
    let patch, patch_ok = json::as_string(json::member(root, "patch"));
    let files_node = json::member(root, "files");
    let tables_node = json::member(root, "tables");
    if !patch_ok || !is_object(files_node) || !is_object(tables_node) { return false; }
    guard files_node else { return false; }
    guard tables_node else { return false; }
    if !valid_patch(patch) { return false; }
    out.patch = arena_text(arena, patch);
    json::each(files_node) { entry =>
        if is_object(entry) {
            let size, size_ok = json::as_i64(json::member(entry, "size"));
            let hash, hash_ok = json::as_string(json::member(entry, "sha256"));
            if size_ok && size >= 0 && hash_ok && valid_sha256(hash) {
                out.files.push(FileDigest {
                    name:   arena_text(arena, entry.key),
                    size:   size,
                    sha256: arena_text(arena, hash),
                });
            }
        }
    };
    json::each(tables_node) { entry =>
        let target, target_ok = json::as_string(entry);
        if target_ok {
            out.tables.push(TableDigest {
                name:   arena_text(arena, entry.key),
                target: arena_text(arena, target),
            });
        }
    };
    let partial, partial_ok = json::as_bool(json::member(root, "partial"));
    out.partial = partial_ok && partial;
    out.present = true;
    return true;
}

fn checked_manifest(root: u8[:], requested: u8[:], arena: u8[>..]&, out: CacheManifest&) -> u8[>..] {
    let path = str(root, "/manifest.json");
    if !file_exists(path) {
        clear_manifest(out);
        return str("");
    }
    if !load_manifest(path, arena, out) {
        clear_manifest(out);
        return str("Invalid patch manifest: ", path);
    }
    if requested.len > 0 && out.patch != requested {
        return str("Requested build ", requested, ", cache contains ", out.patch);
    }
    return str("");
}

fn folder_name(root: u8[:]) -> const u8[:] {
    var end = root.len;
    while end > 0 && root[end - 1] == '/' { end--; }
    if end == 0 { return ""; }
    var start = end;
    while start > 0 && root[start - 1] != '/' { start--; }
    return root[start..end];
}

struct BuildChoice { found: bool = false, failed: bool = false, text: u8[>..] = [] }

fn client_build(root: u8[:], requested: u8[:]) -> BuildChoice {
    var arena: u8[>..] = [];
    var manifest = CacheManifest {};
    let err = checked_manifest(root, requested, arena, manifest);
    if err.len > 0 { return BuildChoice { found: false, failed: true, text: err }; }
    if manifest.present {
        var build: u8[>..] = [];
        build.append(manifest.patch);
        return BuildChoice { found: true, failed: false, text: build };
    }
    let folder = folder_name(root);
    if valid_patch(folder) {
        if requested.len > 0 && requested != folder {
            return BuildChoice {
                found: false, failed: true,
                text:  str("Requested build ", requested, ", folder identifies ", folder),
            };
        }
        var build: u8[>..] = [];
        build.append(folder);
        return BuildChoice { found: true, failed: false, text: build };
    }
    if requested.len > 0 {
        var build: u8[>..] = [];
        build.append(requested);
        return BuildChoice { found: true, failed: false, text: build };
    }
    return BuildChoice { found: false, failed: false, text: [] };
}

fn poe2_build(root: u8[:], requested: u8[:]) -> BuildChoice {
    return client_build(root, requested);
}

fn gem_source(root: u8[:], requested: u8[:]) -> BuildChoice {
    let choice = client_build(root, requested);
    if choice.failed { return choice; }
    if !choice.found {
        return BuildChoice {
            found: false, failed: true,
            text:  str("Unknown PoE 2 build in ", root, ". Specify --patch BUILD for these files."),
        };
    }
    return choice;
}

struct PinnedResult { failed: bool = false, text: u8[>..] = [] }

fn mixed_archive_error(root: u8[:]) -> u8[>..] {
    if file_exists(str(root, "/Content.ggpk")) && file_exists(str(root, "/Bundles2/_.index.bin")) {
        return str(root, " contains both Content.ggpk and Bundles2/_.index.bin; use a separate cache");
    }
    return str("");
}

// Select the build and pinned index together, checking the mixed cache first as
// pinned_index_sha256 does before manifest validation.
fn resolve_pinned(root: u8[:], requested: u8[:], digest: u8[>..]&) -> BuildChoice {
    let mixed = mixed_archive_error(root);
    if mixed.len > 0 { return BuildChoice { found: false, failed: true, text: mixed }; }
    let choice = client_build(root, requested);
    if choice.failed { return choice; }
    if !choice.found {
        return BuildChoice {
            found: false, failed: true,
            text:  str("Unknown PoE 2 build in ", root, ". Specify --patch BUILD for these files."),
        };
    }
    let pinned = pinned_index(root, choice.text[..]);
    if pinned.failed { return BuildChoice { found: false, failed: true, text: copy_text(pinned.text[..]) }; }
    digest.clear();
    digest.append(pinned.text[..]);
    return choice;
}

fn pinned_index(root: u8[:], patch: u8[:]) -> PinnedResult {
    let archive = str(root, "/Content.ggpk");
    let index = str(root, "/Bundles2/_.index.bin");
    let mixed = mixed_archive_error(root);
    if mixed.len > 0 {
        return PinnedResult { failed: true, text: mixed };
    }
    var arena: u8[>..] = [];
    var manifest = CacheManifest {};
    let err = checked_manifest(root, patch, arena, manifest);
    if err.len > 0 { return PinnedResult { failed: true, text: err }; }
    if !manifest.present {
        let folder = folder_name(root);
        if valid_patch(folder) && folder != patch {
            return PinnedResult {
                failed: true,
                text:   str("Requested build ", patch, ", folder identifies ", folder),
            };
        }
    }
    var digest: u8[>..] = [];
    if !file_sha256_hex(index, digest) {
        return PinnedResult { failed: true, text: str("Cannot read ", index) };
    }
    if manifest.present {
        var found = false;
        for entry in manifest.files {
            if entry.name != "Bundles2/_.index.bin" { continue; }
            found = true;
            if entry.sha256 != digest[..] {
                return PinnedResult {
                    failed: true,
                    text:   str("Bundle index does not match the manifest for ", patch),
                };
            }
        }
        if !found {
            return PinnedResult {
                failed: true,
                text:   str("Bundle index does not match the manifest for ", patch),
            };
        }
    }
    return PinnedResult { failed: false, text: digest };
}

// -------------------------- local paths and contexts ---------------------------

struct PathResult { failed: bool = false, text: u8[>..] = [] }

fn cwd_path() -> u8[>..] {
    var buffer: u8[4096] = [0; 4096];
    let n = source_cwd(buffer[..]);
    var out: u8[>..] = [];
    if n > 0 && n <= buffer.len { out.append(buffer[..n]); }
    return out;
}

fn normalize_segments(path: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    if path.len > 0 && path[0] == '/' { out.push('/'); }
    for part in split(path, '/') {
        if part.len == 0 || part == "." { continue; }
        if part == ".." {
            if out.len > 0 && !(out.len == 1 && out[0] == '/') {
                var cut = out.len;
                while cut > 0 && out[cut - 1] != '/' { cut--; }
                if cut > 0 { out.resize(cut); }
                else { out.clear(); }
            }
            continue;
        }
        if out.len > 0 && out[out.len - 1] != '/' { out.push('/'); }
        out.append(part);
    }
    if out.len == 0 { out.push('.'); }
    return out;
}

fn parent_path(path: u8[:]) -> u8[>..] {
    var end = path.len;
    while end > 0 && path[end - 1] == '/' { end--; }
    var cut = end;
    while cut > 0 && path[cut - 1] != '/' { cut--; }
    if cut == 0 { return str("."); }
    while cut > 1 && path[cut - 1] == '/' { cut--; }
    var out: u8[>..] = [];
    out.append(path[..cut]);
    return out;
}

fn equal_fold(a: u8[:], b: u8[:]) -> bool {
    if a.len != b.len { return false; }
    for c, i in a {
        let x = if c >= 'A' && c <= 'Z' { c + 32 } else { c };
        let raw = b[i];
        let y = if raw >= 'A' && raw <= 'Z' { raw + 32 } else { raw };
        if x != y { return false; }
    }
    return true;
}

fn local_path_checked(value: u8[:]) -> PathResult {
    if find(value, "://") >= 0 {
        return PathResult {
            failed: true,
            text:   str("Data must be local, not '", value, "'. Fetch a patch or use --data-dir DIR."),
        };
    }
    var raw: u8[>..] = [];
    if value == "~" || starts_with(value, "~/") {
        var home: u8[>..] = [];
        if !env("HOME", home) {
            return PathResult { failed: true, text: str("Cannot determine home folder.") };
        }
        raw.append(home);
        raw.append(value[1..]);
    } else { raw.append(value); }
    var joined: u8[>..] = [];
    if raw.len == 0 || raw[0] != '/' {
        let cwd = cwd_path();
        if cwd.len > 0 {
            joined.append(cwd);
            if joined[joined.len - 1] != '/' { joined.push('/'); }
        }
    }
    joined.append(raw[..]);
    var normalized = normalize_segments(joined[..]);
    if !is_dir(normalized[..]) {
        return PathResult {
            failed: true,
            text:   str("Data directory does not exist: ", normalized[..], ". Use --data-dir DIR to override it."),
        };
    }
    if equal_fold(folder_name(normalized[..]), "bundles2")
        && file_exists(str(normalized[..], "/_.index.bin")) {
        return PathResult { failed: false, text: parent_path(normalized[..]) };
    }
    return PathResult { failed: false, text: normalized };
}

root struct DataContext {
    id:            i64                  = 0,
    game:          i64                  = 2,
    language:      u8[>..]              = [],
    patch:         u8[>..]              = [],
    base_path:     u8[>..]              = [],
    resolved:      bool                 = false,
    spec_build:    u8[>..]              = [],
    layout_digest: u8[>..]              = [],
    tables:        game::TableSpec[>..] = [],
}

var next_context_id: i64 = 0;

struct ActiveEntry { id: i64 = 0, length: i64 = 0, language: u8[256] = [0; 256] }
var active_stack: ActiveEntry[16] = [ActiveEntry {}; 16];
var active_depth: i64             = 0;

fn copy_text(text: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.append(text);
    return out;
}

fn init_context(ctx: DataContext&, base_path: u8[:], language: u8[:], patch: u8[:], game_id: i64) -> u8[>..] {
    if game_id != 1 && game_id != 2 {
        return str(game_id, " is not a valid game");
    }
    if patch.len > 0 && !valid_patch(patch) {
        return str("Invalid patch version '", patch, "'; expected dotted numbers");
    }
    next_context_id++;
    let lang = if language.len == 0 { "English" } else { language };
    ctx.id = next_context_id;
    ctx.game = game_id;
    ctx.language.clear(); ctx.language.append(lang);
    ctx.patch.clear(); ctx.patch.append(patch);
    ctx.base_path.clear(); ctx.base_path.append(base_path);
    ctx.resolved = false;
    ctx.spec_build.clear();
    ctx.layout_digest.clear();
    ctx.tables.clear();
    return str("");
}

fn resolve_specification(ctx: DataContext&) -> u8[>..] {
    if ctx.resolved { return str(""); }
    var build: u8[>..] = [];
    if ctx.game == 2 {
        let choice = client_build(ctx.base_path[..], ctx.patch[..]);
        if choice.failed { return copy_text(choice.text[..]); }
        if choice.found { build.append(choice.text[..]); }
    }
    ctx.spec_build.clear();
    ctx.spec_build.append(build[..]);
    let digest = game::layout_digest_for(ctx.game, ctx.spec_build[..]);
    ctx.layout_digest.clear();
    ctx.layout_digest.append(digest);
    let catalog = game::catalog(ctx.game, ctx.spec_build[..]);
    ctx.tables.clear();
    for table in catalog { ctx.tables.push(table); }
    ctx.resolved = true;
    return str("");
}

fn specification(ctx: DataContext&) -> game::TableSpec[>..] {
    let err = resolve_specification(ctx);
    if err.len > 0 { abort(err); }
    var out: game::TableSpec[>..] = [];
    for table in ctx.tables { out.push(table); }
    return out;
}

fn push_data_context(ctx: DataContext&) {
    if active_depth >= active_stack.len { return; }
    let n = min(ctx.language.len, active_stack[active_depth].language.len);
    active_stack[active_depth].id = ctx.id;
    active_stack[active_depth].length = n;
    for i in n { active_stack[active_depth].language[i] = ctx.language[i]; }
    active_depth++;
}

fn pop_data_context() {
    if active_depth > 0 { active_depth--; }
}

fn active_context_id() -> i64 {
    if active_depth == 0 { return 0; }
    return active_stack[active_depth - 1].id;
}

fn active_data_id() -> i64 { return active_context_id(); }

fn get_language(configured: u8[:]) -> u8[>..] {
    if active_depth > 0 {
        let d = active_depth - 1;
        return copy_text(active_stack[d].language[..active_stack[d].length]);
    }
    var out: u8[>..] = [];
    if configured.len > 0 { out.append(configured); }
    else { out.append("English"); }
    return out;
}

fn schema_fields(game_id: i64, patch: u8[:], table: u8[:], field: u8[:]) -> bool {
    for column in game::schema(game_id, patch, table) {
        if column.name == field { return true; }
    }
    return false;
}

// ------------------------------ installed clients ------------------------------

fn valid_install(folder: u8[:]) -> bool {
    return file_exists(str(folder, "/Bundles2/_.index.bin")) || file_exists(str(folder, "/Content.ggpk"));
}

fn steam_libraries(root: u8[:], arena: u8[>..]&, out: const u8[:][>..]&) {
    let start = arena.len;
    arena.append(root);
    out.push(arena[start..]);
    let file = str(root, "/steamapps/libraryfolders.vdf");
    var text: u8[>..] = [];
    if !read_file(file, text) || !valid_utf8(text[..]) { return; }
    for line in split(text[..], '\n') {
        var at = 0;
        while at < line.len && (line[at] == ' ' || line[at] == '\t' || line[at] == '\r') { at++; }
        if !starts_with(line[at..], "\"path\"") { continue; }
        at += 6;
        while at < line.len && (line[at] == ' ' || line[at] == '\t') { at++; }
        if at >= line.len || line[at] != '"' { continue; }
        at++;
        let value_start = at;
        while at < line.len && line[at] != '"' { at++; }
        if at >= line.len || at == value_start { continue; }
        var cleaned: u8[>..] = [];
        let raw = line[value_start..at];
        var i = 0;
        while i < raw.len {
            if raw[i] == '\\' && i + 1 < raw.len && raw[i + 1] == '\\' { cleaned.push('\\'); i += 2; }
            else { cleaned.push(raw[i]); i++; }
        }
        let path_start = arena.len;
        arena.append(cleaned[..]);
        if arena.len > path_start { out.push(arena[path_start..]); }
    }
}

fn matching_steam_client(root: u8[:], game_id: i64, digest: u8[:], steam_root: u8[:]) -> u8[>..] {
    let index = str(root, "/Bundles2/_.index.bin");
    var root_bytes: u8[>..] = [];
    if !read_file(index, root_bytes) { return []; }
    let client = if game_id == 1 { "Path of Exile" } else if game_id == 2 { "Path of Exile 2" } else { return []; };
    let picked_root = local_path_checked(root);
    var arena:     u8[>..]          = [];
    var libraries: const u8[:][>..] = [];
    if steam_root.len > 0 { steam_libraries(steam_root, arena, libraries); }
    for library in libraries {
        let folder = str(library, "/steamapps/common/", client);
        let picked_folder = local_path_checked(folder[..]);
        if !picked_root.failed && !picked_folder.failed && picked_root.text == picked_folder.text { continue; }
        var candidate: u8[>..] = [];
        if !read_file(str(folder[..], "/Bundles2/_.index.bin"), candidate) { continue; }
        if candidate.len != root_bytes.len { continue; }
        if sha256_hex(candidate[..]) == digest { return copy_text(folder[..]); }
    }
    return [];
}

fn poe1_installation(registry_ggg: u8[:], registry_garena: u8[:], steam_root: u8[:], distributor: i64) -> u8[>..] {
    if (distributor & 1) != 0 && registry_ggg.len > 0 && valid_install(registry_ggg) {
        return copy_text(registry_ggg);
    }
    if (distributor & 2) != 0 && steam_root.len > 0 {
        var arena:     u8[>..]          = [];
        var libraries: const u8[:][>..] = [];
        steam_libraries(steam_root, arena, libraries);
        for library in libraries {
            let folder = str(library, "/steamapps/common/Path of Exile");
            if valid_install(folder[..]) { return copy_text(folder[..]); }
        }
    }
    if (distributor & 4) != 0 && registry_garena.len > 0 && valid_install(registry_garena) {
        return copy_text(registry_garena);
    }
    return [];
}
