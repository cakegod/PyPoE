namespace storage;
import binary;
import std;

// The directory stream is itself a chunked bundle inside the index. Only
// full-cache operations request it. Individual table lookups remain sparse.
root struct DirectoryScan {
    game_id: i64,
    data:    u8[>..]          = [],
    paths:   const u8[:][>..] = [],
    bytes:   i64              = 0,
}

fn collect_directory(scan: DirectoryScan&, raw: u8[:]) -> bool {
    var words:    u8[>..]          = [];
    var prefixes: const u8[:][>..] = [];
    var defining = false;
    var at = 0;
    var first = true;
    var tables = false;
    var descriptions = false;
    var items = false;
    var graphs = false;
    var expanded = 0;
    while at <= raw.len - 4 {
        let code: i64 = binary::u32le(raw, at);
        at += 4;
        if code == 0 {
            defining = !defining;
            if defining { prefixes.clear(); }
            continue;
        }
        let start = at;
        while at < raw.len && raw[at] != 0 { at++; }
        if at == raw.len { return false; }
        var name: u8[>..] = [];
        if code <= prefixes.len { name.append(prefixes[code - 1]); }
        name.append(raw[start..at]);
        at++;
        expanded += name.len;
        if name.len > 65536 || expanded > 67108864 { return false; }
        if defining { let first_byte = words.len; words.append(name); prefixes.push(words[first_byte..]); continue; }
        if first {
            first = false;
            var cut = name.len;
            while cut > 0 && name[cut - 1] != '/' { cut--; }
            let folder = name[..cut];
            tables = folder == "data/" || (scan.game_id == 2 && folder == "data/balance/");
            descriptions = starts_with(folder, if scan.game_id == 2 { "data/statdescriptions/" } else { "metadata/statdescriptions/" });
            items = starts_with(folder, "metadata/items/");
            graphs = scan.game_id == 1 && starts_with(folder, "metadata/");
            if !tables && !descriptions && !items && !graphs { return true; }
        }
        if descriptions || (items && ends_with(name, ".it")) || (graphs && ends_with(name, ".psg"))
            || (tables && (ends_with(name, ".datc64") || ends_with(name, ".dat64") || ends_with(name, ".dat"))) {
            scan.bytes += name.len;
            if scan.bytes > 134217728 || scan.paths.len >= 1048576 || !safe(name) { return false; }
            let first_byte = scan.data.len; scan.data.append(name); scan.paths.push(scan.data[first_byte..]);
        }
    }
    return at == raw.len;
}

fn read_directories(scan: DirectoryScan&, path: u8[:], b: Bundle&, start: i64, count: i64) -> bool {
    let size = count * 20;
    var raw: u8[>..] = [];
    if !read_span(path, b, start, b.total - start, raw) || size > raw.len - 60 { return false; }
    let stream = raw[size..];
    let length = binary::u64le(stream, 20);
    let chunks:     i64 = binary::u32le(stream, 36);
    let chunk_size: i64 = binary::u32le(stream, 40);
    if length > 268435456 || chunk_size == 0 || chunk_size > 4194304 || chunks > 1048576 { return false; }
    let total = length as i64;
    if chunks != (total + chunk_size - 1) / chunk_size || chunks > (stream.len - 60) / 4 { return false; }
    var payload: u8[>..] = [];
    payload.resize(total + 64, 0);
    var offset = 60 + 4 * chunks;
    for i in chunks {
        let n: i64 = binary::u32le(stream, 60 + 4 * i);
        if n < 2 || n > 8388608 || n > stream.len - offset { return false; }
        let pos = i * chunk_size;
        let end = min(total, pos + chunk_size);
        if decode_block(stream[offset..offset + n], payload[pos..end + 64], 0) != 1 { return false; }
        offset += n;
    }
    for i in count {
        let pos: i64 = binary::u32le(raw, 20 * i + 8);
        let len: i64 = binary::u32le(raw, 20 * i + 12);
        if len > total - pos || !scan.collect_directory(payload[pos..pos + len]) { return false; }
    }
    return true;
}

fn bundle_name(idx: Index&, number: i64) -> const u8[:] {
    if number < 0 || number >= idx.offsets.len { return ""; }
    let at = idx.offsets[number];
    let name = idx.names[at + 4..at + 4 + binary::u32le(idx.names, at)];
    if !safe(name) { return ""; }
    return name;
}

fn bundle_number(idx: Index&, path: u8[:]) -> i64 {
    let hit = idx.entries.get(key(path, idx.seed));
    if hit { return hit.bundle; }
    return -1;
}
