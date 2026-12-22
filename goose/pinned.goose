import std;
import os;
import json;

extern fn content_sha256(bytes: const u8[:], out: u8[:]) -> i32;
extern fn file_sha256(path: const u8[:], out: u8[:], expected: i64) -> i32;

fn index_digest(path: u8[:]) -> u8[>..] {
    var digest: u8[32] = [0; 32];
    if file_sha256(terminated(path), digest[..], -1) == 0 { fail(str("Cannot read ", path)); }
    return hex_digest(digest);
}

fn content_digest(text: u8[:]) -> u8[>..] {
    var digest: u8[32] = [0; 32];
    if content_sha256(text, digest[..]) == 0 { fail("Cannot hash the source document."); }
    return hex_digest(digest);
}

fn hex_digest(digest: u8[:]) -> u8[>..] {
    let hex = "0123456789abcdef";
    var result: u8[>..] = [];
    for c in digest { result.push(hex[c / 16]); result.push(hex[c % 16]); }
    return result;
}

fn json_object(node: json::Node?) -> bool {
    guard node else { return false; }
    return match node.val { Obj => true, _ => false };
}

// Keep the build and digest together. Never identify an archive with a hash of
// the loose index next to it, or use a manifest's digest without reading it.
fn pinned_build(root: u8[:], requested: u8[:], digest: u8[>..]&) -> u8[>..] {
    let path = str(root, "/manifest.json");
    let relative = "Bundles2/_.index.bin";
    let index = str(root, "/", relative);
    var build:    u8[>..] = [];
    var expected: u8[>..] = [];
    let pinned = file_exists(path);
    if pinned {
        var text:    u8[>..]         = [];
        var nodes:   json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let invalid = str("Invalid patch manifest: ", path);
        if !read_file(path, text) { fail(invalid); }
        let manifest, err = json::parse(text, nodes, decoded);
        guard manifest else { fail(invalid); return str(""); }
        let files = json::member(manifest, "files");
        build.append(field(manifest, "patch"));
        if !build_number(build) || !json_object(files) || !json_object(json::member(manifest, "tables")) { fail(invalid); }
        if requested.len > 0 && requested != build { fail(str("Requested build ", requested, ", cache contains ", build)); }
        let entry = json::member(files, relative);
        let size, valid = json::as_i64(json::member(entry, "size"));
        if valid && size >= 0 {
            let hash, ok = json::as_string(json::member(entry, "sha256"));
            if ok { expected.append(hash); }
        }
    } else {
        let parts = split(root, '/');
        let folder = parts[parts.len - 1];
        if build_number(folder) {
            if requested.len > 0 && requested != folder { fail(str("Requested build ", requested, ", folder identifies ", folder)); }
            build.append(folder);
        } else if requested.len > 0 { build.append(requested); }
        else { fail(str("Unknown PoE 2 build in ", root, ". Specify --patch BUILD for these files.")); }
    }
    if file_exists(str(root, "/Content.ggpk")) && file_exists(index) {
        fail(str(root, " contains both Content.ggpk and ", relative, "; use a separate cache"));
    }
    digest.append(index_digest(index));
    if pinned && expected != digest { fail(str("Bundle index does not match the manifest for ", build)); }
    return build;
}
