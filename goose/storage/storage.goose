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

// Read at most one compressed and one decoded chunk at a time. A negative
// length is used only for the top-level index, which is shared by all reads.
fn span(path: u8[:], start: i64, length: i64, out: u8[>..]&) -> bool {
    var header: u8[>..] = [];
    if read_file(path, 0, 60, header) != 60 { return false; }
    let total = binary::u64le(header, 20);
    let count: i64 = binary::u32le(header, 36);
    let size:  i64 = binary::u32le(header, 40);
    if total > 0x7fffffff || count <= 0 || count > 1048576 || size <= 0 || size > 4194304 { return false; }
    let decoded = total as i64;
    let bytes = if length < 0 { decoded } else { length };
    if count != (decoded + size - 1) / size || start < 0 || bytes > 268435456 || start > decoded - bytes { return false; }
    if read_file(path, 60, count * 4, header) != count * 4 { return false; }
    var offset = header.len;
    let end = start + bytes;
    for i in count {
        let packed: i64 = binary::u32le(header, 60 + 4 * i);
        if packed < 2 || packed > 8388608 { return false; }
        let pos = i * size;
        if pos >= end { break; }
        if pos + size > start {
            var raw: u8[>..] = [];
            if read_file(path, offset, packed, raw) != packed { return false; }
            var chunk: u8[>..] = [];
            if !unpack(raw, min(size, decoded - pos), chunk) { return false; }
            out.append(chunk[max(0, start - pos)..min(chunk.len, end - pos)]);
        }
        offset += packed;
    }
    return true;
}

fn index_data(root: u8[:], out: u8[>..]&) -> bool {
    let file = str(root, "/Bundles2/_.index.bin");
    return !file_exists(file) || span(file, 0, -1, out);
}

fn load(root: u8[:], path: u8[:], index: u8[:], out: u8[>..]&) -> bool {
    if !safe(path) { return false; }
    if index.len != 0 {
        let n, ok = binary::read_u32le(index, 0);
        if !ok || n > (index.len - 4) / 8 { return false; }
        var names: const u8[:][>..] = [];
        var pos = 4;
        for i in n {
            let length, got = binary::read_u32le(index, pos);
            if !got || length > index.len - pos - 8 { return false; }
            names.push(index[pos + 4..pos + 4 + length]);
            pos += 8 + length;
        }
        let files, valid = binary::read_u32le(index, pos);
        pos += 4;
        if !valid || files > (index.len - pos - 12) / 20 { return false; }
        let end = pos + 20 * (files as i64);
        let dirs = binary::u32le(index, end);
        if dirs == 0 || dirs > (index.len - end - 4) / 20 { return false; }
        let hash = key(path, binary::u64le(index, end + 4));
        var cursor = end;
        while cursor > pos {
            cursor -= 20;
            if binary::u64le(index, cursor) != hash { continue; }
            let id = binary::u32le(index, cursor + 8);
            if id >= names.len || !safe(names[id]) { return false; }
            let bundle = str(root, "/Bundles2/", names[id], ".bundle.bin");
            return span(bundle, binary::u32le(index, cursor + 12), binary::u32le(index, cursor + 16), out);
        }
    }
    let file = str(root, "/", path);
    let bytes = read_file(file, 0, 268435457, out);
    return bytes >= 0 && bytes <= 268435456;
}

fn extract(root: u8[:], path: u8[:], out: u8[>..]&) -> bool {
    var index: u8[>..] = [];
    return index_data(root, index) && load(root, path, index, out);
}
