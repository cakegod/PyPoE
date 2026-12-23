import std;
import os;
import json;
import source from "./source";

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
    let choice = source::client_build(root, requested);
    if choice.failed { fail(choice.text); }
    if !choice.found { fail(str("Unknown PoE 2 build in ", root, ". Specify --patch BUILD for these files.")); }
    let pinned = source::pinned_index(root, choice.text[..]);
    if pinned.failed { fail(pinned.text); }
    digest.clear();
    digest.append(pinned.text);
    return source::copy_text(choice.text[..]);
}
