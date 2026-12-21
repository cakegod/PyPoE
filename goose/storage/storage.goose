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

// Resolve only requested ASCII client paths. A GGPK directory holds absolute
// offsets, not contiguous children. Never scan free space or decompress siblings.
struct Region { offset: i64, size: i64 }

fn archive_file(path: u8[:], entry: u8[:]) -> Region {
    let bad = Region { 0, 0 };
    var header: u8[>..] = [];
    if read_file(path, 0, 28, header) != 28 || header[4..8] != "GGPK" || binary::u32le(header, 0) != 28 { return bad; }
    let version = binary::u32le(header, 8);
    let width = if version == 4 { 4 } else { 2 };
    let parts = split(entry, '/');
    let root, ok = binary::read_i64le(header, 12);
    var directory = root;
    for component, depth in parts {
        var dir: u8[>..] = [];
        if directory < 28 || directory > 0x7fffffffffffffff - 0xffffffff { return bad; }
        if read_file(path, directory, 48, dir) != 48 || dir[4..8] != "PDIR" { return bad; }
        let length: i64 = binary::u32le(dir, 0);
        let start = 48 + width * binary::u32le(dir, 8);
        let n: i64 = binary::u32le(dir, 12);
        if n > 1048576 || start + n * 12 != length { return bad; }
        var entries: u8[>..] = [];
        if read_file(path, directory + start, n * 12, entries) != n * 12 { return bad; }
        var next = -1;
        let leaf = depth + 1 == parts.len;
        let fixed = if leaf { 44 } else { 48 };
        let bytes = (component.len + 1) * width;
        let needle = str(component);
        to_lower(needle);
        for j in n {
            let at, valid = binary::read_i64le(entries, (n - j - 1) * 12 + 4);
            if !valid || at < 28 || at > 0x7fffffffffffffff - 0xffffffff { return bad; }
            var record: u8[>..] = [];
            if read_file(path, at, fixed + bytes, record) < 12 { return bad; }
            if record[4..8] != (if leaf { "FILE" } else { "PDIR" }) || binary::u32le(record, 8) != component.len + 1 { continue; }
            let size: i64 = binary::u32le(record, 0);
            if size < fixed + bytes || record.len < fixed + bytes { return bad; }
            var match_name = true;
            for i in component.len + 1 {
                let offset = fixed + i * width;
                let c = if width == 4 { binary::u32le(record, offset) } else { binary::u16le(record, offset) as u32 };
                let lower = if c >= 'A' && c <= 'Z' { c + 32 } else { c };
                if lower != (if i == component.len { 0 } else { needle[i] as i64 }) { match_name = false; break; }
            }
            if !match_name { continue; }
            if leaf { return Region { at + fixed + bytes, size - fixed - bytes }; }
            next = at;
            break;
        }
        if next < 0 { return bad; }
        directory = next;
    }
    return bad;
}

fn bundle_span(root: u8[:], file: u8[:], start: i64, length: i64, out: u8[>..]&) -> bool {
    let loose = str(root, "/Bundles2/", file);
    if file_exists(loose) { return span(loose, Region { 0, 0x7fffffffffffffff }, start, length, out); }
    let archive = str(root, "/Content.ggpk");
    let region = archive_file(archive, str("Bundles2/", file));
    return region.size > 0 && span(archive, region, start, length, out);
}

// Read at most one compressed and one decoded chunk at a time. A negative
// length is used only for the top-level index, which is shared by all reads.
fn span(path: u8[:], region: Region, start: i64, length: i64, out: u8[>..]&) -> bool {
    var header: u8[>..] = [];
    if region.size < 60 || read_file(path, region.offset, 60, header) != 60 { return false; }
    let total = binary::u64le(header, 20);
    let count: i64 = binary::u32le(header, 36);
    let size:  i64 = binary::u32le(header, 40);
    if total > 0x7fffffff || count <= 0 || count > 1048576 || size <= 0 || size > 4194304 { return false; }
    let decoded = total as i64;
    let bytes = if length < 0 { decoded } else { length };
    if count != (decoded + size - 1) / size || start < 0 || bytes > 268435456 || start > decoded - bytes { return false; }
    if region.size < 60 + count * 4 || read_file(path, region.offset + 60, count * 4, header) != count * 4 { return false; }
    var offset = header.len;
    let end = start + bytes;
    for i in count {
        let packed: i64 = binary::u32le(header, 60 + 4 * i);
        if packed < 2 || packed > 8388608 { return false; }
        let pos = i * size;
        if pos >= end { break; }
        if pos + size > start {
            var raw: u8[>..] = [];
            if offset > region.size - packed || read_file(path, region.offset + offset, packed, raw) != packed { return false; }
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
    if !file_exists(file) && !file_exists(str(root, "/Content.ggpk")) { return true; }
    return bundle_span(root, "_.index.bin", 0, -1, out);
}

fn load(root: u8[:], path: u8[:], index: u8[:], out: u8[>..]&) -> bool {
    var present = false;
    return load_checked(root, path, index, out, present);
}

// A lookup miss permits a fallback. An unreadable indexed file does not.
fn load_checked(root: u8[:], path: u8[:], index: u8[:], out: u8[>..]&, present: bool&) -> bool {
    present = true;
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
            let bundle = str(names[id], ".bundle.bin");
            return bundle_span(root, bundle, binary::u32le(index, cursor + 12), binary::u32le(index, cursor + 16), out);
        }
    }
    let file = str(root, "/", path);
    let bytes = read_file(file, 0, 268435457, out);
    present = bytes >= 0 || file_exists(file);
    return bytes >= 0 && bytes <= 268435456;
}

fn extract(root: u8[:], path: u8[:], out: u8[>..]&) -> bool {
    var index: u8[>..] = [];
    return index_data(root, index) && load(root, path, index, out);
}
