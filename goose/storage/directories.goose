namespace storage;
import binary;
import std;

// The directory stream is itself a chunked bundle inside the index. Only
// full-cache operations request it. Individual table lookups remain sparse.
root struct DirectoryScan {
    game_id:     i64,
    data:        u8[>..]          = [],
    paths:       const u8[:][>..] = [],
    bytes:       i64              = 0,
    matched:     i64              = 0,
    tables_only: bool             = false,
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
        let table = tables && (ends_with(name, ".datc64") || ends_with(name, ".dat64") || ends_with(name, ".dat"));
        if descriptions || (items && ends_with(name, ".it")) || (graphs && ends_with(name, ".psg")) || table {
            scan.bytes += name.len;
            if scan.bytes > 134217728 || scan.matched >= 1048576 || !safe(name) { return false; }
            scan.matched++;
            if scan.tables_only && !table { continue; }
            let first_byte = scan.data.len; scan.data.append(name); scan.paths.push(scan.data[first_byte..]);
        }
    }
    return at == raw.len;
}

// Two page readers reuse scratch across the nested bundle. Every chunk is
// validated, even if directory descriptors omit it or are out of file order.
root struct DirectoryPages {
    size:  i64, current: i64 = -1,
    bytes: u8[>..]           = [], seen: bool[>..] = [],
}

fn page<Read>(p: DirectoryPages&, id: i64) -> bool {
    if id < 0 || id >= p.seen.len { return false; }
    if p.current == id { return true; }
    p.bytes.clear();
    if !Read(id, p.bytes) { return false; }
    p.current = id;
    p.seen[id] = true;
    return true;
}

fn read_pages<Read>(p: DirectoryPages&, start: i64, length: i64, out: u8[>..]&) -> bool {
    var at = start;
    let end = start + length;
    while at < end {
        if !p.page(at / p.size, Read) { return false; }
        let offset = at % p.size;
        let n = min(p.bytes.len - offset, end - at);
        if n <= 0 { return false; }
        out.append(p.bytes[offset..offset + n]);
        at += n;
    }
    return true;
}

fn read_directories(scan: DirectoryScan&, path: u8[:], b: Bundle&, start: i64, count: i64) -> bool {
    let size = count * 20;
    let limit = b.total - start;
    if size > limit - 60 || limit > 268435456 { return false; }

    var outer = DirectoryPages { b.size };
    outer.seen.resize((b.total + b.size - 1) / b.size, false);
    fn outer_page(id: i64, out: u8[>..]&) -> bool {
        let pos = id * b.size;
        return read_span(path, b, pos, min(b.size, b.total - pos), out);
    }

    var raw: u8[>..] = [];
    if !outer.read_pages(start, size + 60, raw, outer_page) { return false; }
    let length = binary::u64le(raw, size + 20);
    let chunks:     i64 = binary::u32le(raw, size + 36);
    let chunk_size: i64 = binary::u32le(raw, size + 40);
    if length > 268435456 || chunk_size == 0 || chunk_size > 4194304 || chunks > 1048576 { return false; }
    let total = length as i64;
    if chunks != (total + chunk_size - 1) / chunk_size || chunks > (limit - size - 60) / 4 { return false; }
    var lens: u8[>..] = [];
    var offset = start + size + 60 + 4 * chunks;
    if !outer.read_pages(start + size + 60, 4 * chunks, lens, outer_page) { return false; }
    var offsets: i64[>..] = [offset];
    for i in chunks {
        let n: i64 = binary::u32le(lens, 4 * i);
        if n < 2 || n > 8388608 || n > b.total - offset { return false; }
        offset += n;
        offsets.push(offset);
    }

    var inner = DirectoryPages { chunk_size };
    inner.seen.resize(chunks, false);
    fn inner_page(id: i64, out: u8[>..]&) -> bool {
        var packed: u8[>..] = [];
        if !outer.read_pages(offsets[id], offsets[id + 1] - offsets[id], packed, outer_page) { return false; }
        let n = min(chunk_size, total - id * chunk_size);
        out.resize(n + 64, 0);
        if decode_block(packed, out[..], 0) != 1 { return false; }
        out.pop_n(64);
        return true;
    }

    // A weird but valid index may repeatedly refer to the same overlapping
    // ranges in a different order. Bound redundant page decodes: only when
    // the recorded traversal would exceed two complete passes, materialize
    // the inner payload once. This never retains the packed directory archive.
    var visits = 0; var last = -1;
    var outer_visits = 0; var outer_last = outer.current;
    for i in count {
        let pos: i64 = binary::u32le(raw, 20 * i + 8);
        let len: i64 = binary::u32le(raw, 20 * i + 12);
        if len > total - pos { return false; }
        if len == 0 { continue; }
        let first = pos / chunk_size;
        let end = (pos + len - 1) / chunk_size;
        let next = if last == first { first + 1 } else { first };
        if next <= end {
            visits += end - next + 1;
            let begin_outer = offsets[next] / b.size;
            let end_outer = (offsets[end + 1] - 1) / b.size;
            outer_visits += end_outer - begin_outer + (if outer_last == begin_outer { 0 } else { 1 });
            outer_last = end_outer;
        }
        last = end;
    }
    var expanded: u8[>..] = [];
    let random_reads = visits > 2 * chunks + 16 || outer_visits > 2 * (outer.seen.len - start / b.size) + 16;
    if random_reads && !inner.read_pages(0, total, expanded, inner_page) { return false; }

    for i in count {
        let pos: i64 = binary::u32le(raw, 20 * i + 8);
        let len: i64 = binary::u32le(raw, 20 * i + 12);
        if len == 0 { continue; }
        if expanded.len > 0 {
            if !scan.collect_directory(expanded[pos..pos + len]) { return false; }
            continue;
        }
        if !inner.page(pos / chunk_size, inner_page) { return false; }
        let at = pos % chunk_size;
        if len <= inner.bytes.len - at {
            if !scan.collect_directory(inner.bytes[at..at + len]) { return false; }
        } else {
            var directory: u8[>..] = [];
            if !inner.read_pages(pos, len, directory, inner_page) || !scan.collect_directory(directory) { return false; }
        }
    }

    // Preserve failure on unreadable compressed data outside all descriptors,
    // including the outer bundle's unused trailing bytes.
    for i in chunks { if !inner.seen[i] && !inner.page(i, inner_page) { return false; } }
    for i in start / b.size..outer.seen.len { if !outer.seen[i] && !outer.page(i, outer_page) { return false; } }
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
