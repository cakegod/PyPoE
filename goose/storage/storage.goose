namespace storage;
import .directories;
import .common;
import binary;
import dictionary;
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
        var folded_next = -1;
        var folded = bad;
        var has_folded = false;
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
            var exact_match = true;
            var folded_match = true;
            for i in component.len + 1 {
                let offset = fixed + i * width;
                let c = if width == 4 { binary::u32le(record, offset) } else { binary::u16le(record, offset) as u32 };
                if c != (if i == component.len { 0 } else { component[i] as i64 }) { exact_match = false; }
                let lower = if c >= 'A' && c <= 'Z' { c + 32 } else { c };
                if lower != (if i == component.len { 0 } else { needle[i] as i64 }) { folded_match = false; }
                if !exact_match && !folded_match { break; }
            }
            // Python resolves an exact case-sensitive match before a folded one,
            // while each map keeps the last disk duplicate in reverse scan order.
            if exact_match {
                if leaf { return Region { at + fixed + bytes, size - fixed - bytes }; }
                next = at;
                break;
            }
            if folded_match && !has_folded {
                has_folded = true;
                if leaf { folded = Region { at + fixed + bytes, size - fixed - bytes }; }
                else { folded_next = at; }
            }
        }
        if leaf {
            if has_folded { return folded; }
            return bad;
        }
        if next < 0 { next = folded_next; }
        if next < 0 { return bad; }
        directory = next;
    }
    return bad;
}

// A single export can request thousands of tiny .it and .csd entries in the
// same handful of chunks. Keep at most eight decoded 256 KiB blocks. The
// bytes never escape the index and only validated, complete chunks enter it.
struct Block { bundle: i64 = -1, start: i64 = 0, size: i64 = 0, age: i64 = 0 }
struct BlockCache {
    root:   const u8[:] = "",
    blocks: Block[8]    = [Block {}; 8],
    tick:   i64         = 0,
    bytes:  u8[>..]     = [],
}

fn copy_span(cache: BlockCache&, bundle: i64, start: i64, length: i64, out: u8[>..]&) -> bool {
    if bundle < 0 || length <= 0 { return false; }
    for &line, i in cache.blocks {
        if line.bundle != bundle || start < line.start || start - line.start > line.size - length { continue; }
        cache.tick++;
        line.age = cache.tick;
        let begin = i * (262144 + 64) + (start - line.start);
        out.append(cache.bytes[begin..begin + length]);
        return true;
    }
    return false;
}

fn cache_chunk(cache: BlockCache&, bundle: i64, start: i64, packed: u8[:], size: i64) -> bool {
    if size > 262144 || size <= 0 || packed.len < 2 { return false; }
    var slot = 0;
    for line, i in cache.blocks { if line.age < cache.blocks[slot].age { slot = i; } }
    // Reserve the decoder's padding inside each slot. Invalidate the previous
    // entry before decoding so a rejected block can never expose stale bytes.
    let off = slot * (262144 + 64);
    let end = off + size + 64;
    if end > cache.bytes.len { cache.bytes.push_n(0, end - cache.bytes.len); }
    cache.blocks[slot] = Block {};
    if decode_block(packed, cache.bytes[off..end], 0) != 1 { return false; }
    cache.tick++;
    cache.blocks[slot] = Block { bundle, start, size, cache.tick };
    return true;
}

// Match FileSystem._bundle: an existing Content.ggpk always owns bundle reads,
// even when the bundle is absent there and a loose copy exists.
fn bundle_source(root: u8[:], file: u8[:], region: Region&) -> i64 {
    let archive = str(root, "/Content.ggpk");
    if file_exists(archive) {
        region = archive_file(archive, str("Bundles2/", file));
        if region.size > 0 { return 2; }
        region = Region { 0, 0 };
        return 0;
    }
    let loose = str(root, "/Bundles2/", file);
    if file_exists(loose) {
        region = Region { 0, 0x7fffffffffffffff };
        return 1;
    }
    region = Region { 0, 0 };
    return 0;
}

// Match FileSystem.__init__: the archive owns the index whenever Content.ggpk
// exists. A missing archive index is None, never a fallback to the loose index.
fn index_source(root: u8[:], region: Region&) -> i64 {
    let archive = str(root, "/Content.ggpk");
    if file_exists(archive) {
        region = archive_file(archive, "Bundles2/_.index.bin");
        if region.size > 0 { return 2; }
        region = Region { 0, 0 };
        return 0;
    }
    let loose = str(root, "/Bundles2/_.index.bin");
    if file_exists(loose) {
        region = Region { 0, 0x7fffffffffffffff };
        return 1;
    }
    region = Region { 0, 0 };
    return 0;
}

fn index_present(root: u8[:]) -> bool {
    var region = Region { 0, 0 };
    return index_source(root, region) > 0;
}

fn bundle_span(root: u8[:], file: u8[:], entry: Entry&, out: u8[>..]&, index: Index&) -> bool {
    let start = entry.offset;
    let length = entry.size;
    {
        let cache = index.cache;
        if cache && cache.root == root && cache.copy_span(entry.bundle, start, length, out) { return true; }
    }
    var b = Bundle {};
    var region = Region { 0, 0 };
    let kind = bundle_source(root, file, region);
    if kind == 0 { return false; }
    if kind == 2 {
        let archive = str(root, "/Content.ggpk");
        return open_bundle(archive, region, b) && read_span(archive, b, start, length, out);
    }
    let loose = str(root, "/Bundles2/", file);
    if !open_bundle(loose, region, b) { return false; }
    {
        let cache = index.cache;
        if cache && cache.root == root && b.size <= 262144 && length > 0 && start >= 0 && start <= b.total - length {
            let end = start + length;
            let first = start / b.size;
            let last = (end - 1) / b.size;
            // Avoid evicting the entire working set on large streaming reads.
            if last - first < cache.blocks.len {
                for j in last - first + 1 {
                    let i = first + j;
                    let at = i * b.size;
                    let n = min(b.size, b.total - at);
                    let from_pos = max(start, at);
                    let take = min(end, at + n) - from_pos;
                    if first != last && cache.copy_span(entry.bundle, from_pos, take, out) { continue; }
                    let size = b.offsets[i + 1] - b.offsets[i];
                    var packed: u8[>..] = [];
                    if read_file(loose, b.offsets[i], size, packed) != size ||
                        !cache.cache_chunk(entry.bundle, at, packed, n) ||
                        !cache.copy_span(entry.bundle, from_pos, take, out) { return false; }
                }
                return true;
            }
        }
    }
    return read_span(loose, b, start, length, out);
}

// Chunk offsets are relative to the containing file (loose or GGPK).
struct Bundle { total: i64 = 0, size: i64 = 0, offsets: i64[>..] = [] }

fn open_bundle(path: u8[:], region: Region, b: Bundle&) -> bool {
    var header: u8[>..] = [];
    if region.size < 60 || read_file(path, region.offset, 60, header) != 60 { return false; }
    let total = binary::u64le(header, 20);
    let count: i64 = binary::u32le(header, 36);
    b.size = binary::u32le(header, 40);
    if total > 0x7fffffff || count <= 0 || count > 1048576 || b.size <= 0 || b.size > 4194304 { return false; }
    b.total = total as i64;
    if count != (b.total + b.size - 1) / b.size || region.size < 60 + count * 4 { return false; }
    if read_file(path, region.offset + 60, count * 4, header) != count * 4 { return false; }
    var offset = header.len;
    b.offsets.push(region.offset + offset);
    for i in count {
        let packed: i64 = binary::u32le(header, 60 + 4 * i);
        if packed < 2 || packed > 8388608 || offset > region.size - packed { return false; }
        offset += packed;
        b.offsets.push(region.offset + offset);
    }
    return true;
}

fn read_span(path: u8[:], b: Bundle&, start: i64, bytes: i64, out: u8[>..]&) -> bool {
    if start < 0 || bytes < 0 || bytes > 268435456 || start > b.total - bytes { return false; }
    let end = start + bytes;
    var i = start / b.size;
    while i * b.size < end {
        let pos = i * b.size;
        let n = min(b.size, b.total - pos);
        let packed = b.offsets[i + 1] - b.offsets[i];
        var raw: u8[>..] = [];
        if read_file(path, b.offsets[i], packed, raw) != packed { return false; }
        if pos >= start && pos + n <= end {
            let at = out.len;
            out.resize(at + n + 64, 0);
            let ok = decode_block(raw, out[at..], 0) == 1;
            out.pop_n(if ok { 64 } else { n + 64 });
            if !ok { return false; }
        } else {
            var scratch: u8[>..] = [];
            scratch.resize(n + 64, 0);
            if decode_block(raw, scratch, 0) != 1 { return false; }
            out.append(scratch[max(0, start - pos)..min(n, end - pos)]);
        }
        i++;
    }
    return true;
}

struct Entry { bundle: i64, offset: i64, size: i64, primary: bool }
struct Asset { data: const u8[:], readable: bool }
root struct Index {
    cache:   BlockCache?            = null,
    seed:    u64                    = 0,
    names:   u8[>..]                = [],
    offsets: i64[>..]               = [],
    entries: dictionary<u64, Entry> = dictionary<u64, Entry> {},
    frozen:  bool                   = false, files: dictionary<const u8[:], Asset> = dictionary<const u8[:], Asset> {},
}

fn index_data(root: u8[:], paths, idx: Index&, preferred: i64 = -1, scan: DirectoryScan? = null) -> bool {
    var region = Region { 0, 0 };
    let source_kind = index_source(root, region);
    if source_kind == 0 { return true; }
    let path = if source_kind == 2 { str(root, "/Content.ggpk") } else { str(root, "/Bundles2/_.index.bin") };
    var b = Bundle {};
    if !open_bundle(path, region, b) || b.total > 268435456 { return false; }
    fn prefix(need: i64) -> bool {
        if need > b.total { return false; }
        let end = min(b.total, ((need + b.size - 1) / b.size) * b.size);
        if end <= idx.names.len { return true; }
        var chunk: u8[>..] = [];
        if !read_span(path, b, idx.names.len, end - idx.names.len, chunk) { return false; }
        idx.names.append(chunk);
        return true;
    }
    if !prefix(4) { return false; }
    var pos = 4;
    for i in binary::u32le(idx.names, 0) {
        if !prefix(pos + 4) { return false; }
        idx.offsets.push(pos);
        pos += 8 + binary::u32le(idx.names, pos);
    }
    if !prefix(pos + 4) { return false; }
    let files: i64 = binary::u32le(idx.names, pos);
    pos += 4;
    var end = pos + 20 * files;
    var directory: u8[>..] = [];
    if !read_span(path, b, end, 12, directory) { return false; }
    let dirs = binary::u32le(directory, 0);
    if dirs == 0 || dirs > (b.total - end - 4) / 20 { return false; }
    idx.seed = binary::u64le(directory, 4);
    // Reject most hashes with a byte lookup before probing the request set.
    var wanted: bool[>..] = []; wanted.resize(65536, false);
    var left = 0;
    fn request(name: u8[:], primary: bool) {
        let h = key(name, idx.seed);
        wanted[h & 65535] = true;
        // The preferred paths come first. Keep fallback hits, but don't wait
        // for them after resolving every first choice.
        if idx.entries.get(h) { return; }
        if primary { left++; }
        idx.entries.insert(h, Entry { -1, 0, 0, primary });
    }
    for name, i in paths { request(name, preferred < 0 || i < preferred); }
    if scan {
        if !scan.read_directories(path, b, end + 4, dirs) { return false; }
        for name in scan.paths { request(name, true); }
    }
    // Read backwards in whole records: later duplicates shadow earlier ones.
    while end > pos && left > 0 {
        let start = max(pos, end - 20 * 131072);
        var window: u8[>..] = [];
        if !read_span(path, b, start, end - start, window) { return false; }
        var at = window.len;
        while at > 0 {
            at -= 20;
            let h = binary::u64le(window, at);
            if !wanted[h & 65535] { continue; }
            let hit = idx.entries.get(h);
            if hit && hit.bundle < 0 {
                hit.bundle = binary::u32le(window, at + 8);
                hit.offset = binary::u32le(window, at + 12);
                hit.size = binary::u32le(window, at + 16);
                if hit.primary { left--; }
            }
        }
        end = start;
    }
    return true;
}

fn load(root: u8[:], path: u8[:], index: Index&, out: u8[>..]&) -> bool {
    var present = false;
    return load_checked(root, path, index, out, present);
}

// A lookup miss permits a fallback. An unreadable indexed file does not.
fn load_checked(root: u8[:], path: u8[:], index: Index&, out: u8[>..]&, present: bool&) -> bool {
    present = true;
    if !safe(path) { return false; }
    if index.frozen {
        let name = str(path); to_lower(name);
        let entry = index.files.get(name);
        guard entry else { present = false; return false; }
        if !entry.readable { return false; }
        out.append(entry.data); return true;
    }
    let hit = index.entries.get(key(path, index.seed));
    if hit && hit.bundle >= 0 {
        let name = index.bundle_name(hit.bundle);
        if name.len == 0 { return false; }
        return bundle_span(root, str(name, ".bundle.bin"), hit, out, index);
    }
    // Unindexed fallback: archive first, then loose disk only when the archive
    // does not contain the file. An archive hit never falls back to disk.
    let archive = str(root, "/Content.ggpk");
    if file_exists(archive) {
        let region = archive_file(archive, path);
        if region.size > 0 {
            present = true;
            var raw: u8[>..] = [];
            if read_file(archive, region.offset, region.size, raw) != region.size { return false; }
            if raw.len > 268435456 { return false; }
            out.append(raw[..]);
            return true;
        }
    }
    let file = str(root, "/", path);
    let bytes = read_file(file, 0, 268435457, out);
    present = bytes >= 0 || file_exists(file);
    return bytes >= 0 && bytes <= 268435456;
}

fn extract(root: u8[:], path: const u8[:], out: u8[>..]&) -> bool {
    var index = Index {};
    return index_data(root, [path], index) && load(root, path, index, out);
}

fn headers(header: i64) -> u8[>..] {
    let blob = embed_file("../data/headers.bin");
    let size = binary::u32le(blob, header);
    let packed = binary::u32le(blob, header + 4);
    let start = header + 8;
    var raw: u8[>..] = [];
    if !brotli(blob[start..start + packed], size, raw) { abort("Cannot read column metadata."); }
    return raw;
}
