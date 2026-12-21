namespace storage;
import binary;
import std;
import os;

extern fn decode_block(src: const u8[:], dst: u8[:], brotli: i32) -> i32;

fn decode(src: u8[:], n: i64, mode: i32, out: u8[>..]&) -> bool {
    var buffer: u8[>..<] = [];
    buffer.resize(n + 64, 0);
    if decode_block(src, buffer, mode) != 1 { return false; }
    out.append(buffer[..n]);
    return true;
}

fn unpack(src: u8[:], n: i64, out: u8[>..]&) -> bool {
    if n <= 0 || n > 4194304 || src.len < 2 { return false; }
    return decode(src, n, 0, out);
}

fn brotli(src: u8[:], n: i64, out: u8[>..]&) -> bool {
    if n <= 0 || n > 268435456 { return false; }
    return decode(src, n, 1, out);
}

fn safe(path: u8[:]) -> bool {
    if path.len == 0 || contains(path, '\\') || contains(path, 0) { return false; }
    for component in split(path, '/') {
        if component.len == 0 || component == "." || component == ".." { return false; }
    }
    return true;
}

// The index's root directory selects the legacy or current client path convention.
fn key(path: u8[:], root: u64) -> u64 {
    var s = str(path);
    to_lower(s);
    if root == 0x07e47507b4a92e53 {
        s.append("++");
        var hash: u64 = 0xcbf29ce484222325;
        for c in s { hash = (hash ^ c) * 0x100000001b3; }
        return hash;
    }
    let mix: u64 = 0xc6a4a7935bd1e995;
    let value = (root ^ (root >> 47)) * 0x5f7a0ea7e59b19bd;
    let seed = value ^ (value >> 47);
    var h = seed ^ (mix * (s.len as u64));
    var pos = 0;
    while pos <= s.len - 8 {
        let word = binary::u64le(s, pos) * mix;
        h = (h ^ ((word ^ (word >> 47)) * mix)) * mix;
        pos += 8;
    }
    if pos < s.len {
        for c, i in s[pos..] { h ^= (c as u64) << (8 * i); }
        h *= mix;
    }
    h = (h ^ (h >> 47)) * mix;
    return h ^ (h >> 47);
}

fn extract(root: u8[:], path: u8[:], out: u8[>..]&) -> bool {
    return safe(path) && read_file(str(root, "/", path), out);
}
