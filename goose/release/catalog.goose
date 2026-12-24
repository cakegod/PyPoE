namespace release;
import std;
import os;
import json;
import dictionary;

// Read generated directory literals without evaluating Lua. Escaped bytes
// count toward the decoded boundary, not the ordering of its source spelling.
fn ordered_key(previous: u8[:], key: u8[:]) -> bool {
    for i in min(previous.len, key.len) {
        if previous[i] != key[i] { return previous[i] < key[i]; }
    }
    return previous.len < key.len;
}
fn key_end(text: u8[:], key: u8[>..]&) -> i64 {
    if text.len == 0 || text[0] != '"' { return -1; }
    var at = 1;
    while at < text.len {
        let c = text[at]; at++;
        if c == '"' { return at; }
        if c < 32 || c == 127 { return -1; }
        if c != '\\' { key.push(c); continue; }
        if at == text.len { return -1; }
        if text[at] == '"' || text[at] == '\\' { key.push(text[at]); at++; continue; }
        if at + 3 > text.len { return -1; }
        var n = 0;
        for byte in text[at..at + 3] {
            if byte < '0' || byte > '9' { return -1; }
            n = n * 10 + (byte - '0');
        }
        if n > 31 && n != 127 { return -1; }
        key.push(n as u8); at += 3;
    }
    return -1;
}
fn shard_entries(text: const u8[:], count: i64, refs: const u8[:][>..]&, seen: dictionary<const u8[:], i64>&) -> const u8[:] {
    let bad = "Malformed retained shard reference";
    var row = 0;
    var previous: u8[>..] = [];
    var key:      u8[>..] = [];
    var at = 0;
    while at < text.len {
        if text[at] != '{' { return bad; }
        at++;
        if count >= 0 {
            let start = at;
            while at < text.len && text[at] >= '0' && text[at] <= '9' { at++; }
            if at == start || text[start] == '0' { return "Invalid retained row shards"; }
            let n, ok = parse_int(text[start..at]);
            if !ok || n <= row { return "Out-of-order retained row shards"; }
            row = n;
        } else {
            key.clear();
            let end = key_end(text[at..], key);
            if end < 0 || !ordered_key(previous, key) { return "Invalid or out-of-order retained key shards"; }
            previous.clear(); previous.append(key); at += end;
        }
        if at + 68 > text.len || !starts_with(text[at..], ",\"") || text[at + 66..at + 68] != "\"}" { return bad; }
        let hash = text[at + 2..at + 66];
        if !(all(hash) { (it >= '0' && it <= '9') || (it >= 'a' && it <= 'f') }) { return bad; }
        if !seen.get(hash) { seen.insert(hash, refs.len); refs.push(hash); }
        at += 68;
        if at < text.len {
            if !starts_with(text[at..], ",{") { return bad; }
            at++;
        }
    }
    if count >= 0 && row != count { return "Retained row shards disagree with the catalog"; }
    return "";
}
fn referenced_shards(text: const u8[:], count: i64, refs: const u8[:][>..]&) -> const u8[:] {
    refs.clear();
    let invalid = "Malformed retained table directory";
    let start = "[\"parts\"]={";
    let middle = "},[\"keyParts\"]={";
    if find(text, "[\"parts\"]=") < 0 && find(text, "[\"keyParts\"]=") < 0 { return ""; }
    let offset = find(text, start);
    if offset < 0 || !starts_with(text, "return {") || !ends_with(text, "}}") || count < 0 { return invalid; }
    let tail = text[offset + start.len..];
    if find(tail, "},[\"rows\"]={") >= 0 && find(tail, "},[\"ids\"]={") >= 0 { return ""; }
    let cut = find(tail, middle);
    if cut < 0 || cut + middle.len > tail.len - 2 { return invalid; }
    var seen = dictionary<const u8[:], i64> {};
    let rows = shard_entries(tail[..cut], count, refs, seen);
    let error = if rows.len > 0 { rows } else { shard_entries(tail[cut + middle.len..tail.len - 2], -1, refs, seen) };
    if error.len > 0 { refs.clear(); }
    return error;
}
// ---------------------------------------------------------------------------
// Content-addressed Scribunto catalog. The writer keeps every immutable
// dependency as a verified Lua literal shard and records the full decision in
// one manifest. No Lua code is executed while reading or validating it.
// ---------------------------------------------------------------------------

enum CatalogIssue { Absent, Unknown, Error }

struct Dataset {
    name:   const u8[:] = "",
    digest: const u8[:] = "",
    count:  i64         = 0,
    key:    const u8[:] = "",
    build:  const u8[:] = "",
}
root struct Manifest { datasets: Dataset[>..] = [], store: u8[>..] = [] }
struct Shard { digest: const u8[:] = "", path: const u8[:] = "" }
struct UnindexedRow { table: const u8[:] = "", key: const u8[:] = "", row: i64 = 0 }
struct Outcome { name: const u8[:] = "", issue: i64 = 0, dataset: Dataset = Dataset {} }
root struct Catalog {
    store:         u8[>..]                      = [],
    directory:     u8[>..]                      = [],
    build:         u8[>..]                      = [],
    page_bytes:    i64                          = 196608,
    expected:      const u8[:][>..]             = [],
    has_expected:  bool                         = false,
    layout_digest: u8[>..]                      = [],
    shards:        Shard[>..]                   = [],
    shard_index:   dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    outcomes:      Outcome[>..]                 = [],
    outcome_index: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    unindexed:     UnindexedRow[>..]            = [],
}
root struct ReleaseResult {
    text:     u8[>..]      = [],
    retained: Dataset[>..] = [],
    shards:   Shard[>..]   = [],
}
struct Cell {
    kind: i64         = 0,
    b:    bool        = false,
    n:    i64         = 0,
    u:    u64         = 0,
    text: const u8[:] = "",
}

const CATALOG_PAGE_BYTES: i64 = 192 * 1024;
const CATALOG_BLOCK_ROWS: i64 = 2048;

fn nil_cell() -> Cell { return Cell { 0 }; }
fn bool_cell(value: bool) -> Cell { return Cell { 1, value }; }
fn int_cell(value: i64) -> Cell { return Cell { 2, false, value }; }
fn uint_cell(value: u64) -> Cell { return Cell { 3, false, 0, value }; }
fn text_cell(value: u8[:]) -> Cell { return Cell { 4, false, 0, 0, value }; }
fn raw_cell(value: u8[:]) -> Cell { return Cell { 5, false, 0, 0, value }; }
fn nullable_list_literal(ints: i64[:], present: bool[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.push('{');
    for i in ints.len {
        if i > 0 { out.push(','); }
        if i < present.len && !present[i] { out.append("nil"); }
        else { append_i64(out, ints[i]); }
    }
    out.push('}');
    return out;
}

fn keep(cat: Catalog&, text: u8[:]) -> const u8[:] {
    let start = cat.store.len;
    cat.store.append(text);
    return cat.store[start..];
}

fn copy_text(dst: u8[>..]&, src: u8[:]) { dst.append(src); }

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
    var msg: u8[>..] = [];
    msg.append(text);
    msg.push(0x80);
    while msg.len % 64 != 56 { msg.push(0); }
    let bitlen: u64 = (text.len as u64) * 8;
    msg.push(((bitlen >> 56) & 0xff) as u8);
    msg.push(((bitlen >> 48) & 0xff) as u8);
    msg.push(((bitlen >> 40) & 0xff) as u8);
    msg.push(((bitlen >> 32) & 0xff) as u8);
    msg.push(((bitlen >> 24) & 0xff) as u8);
    msg.push(((bitlen >> 16) & 0xff) as u8);
    msg.push(((bitlen >> 8) & 0xff) as u8);
    msg.push((bitlen & 0xff) as u8);
    var w: u32[64] = [0; 64];
    var offset = 0;
    while offset < msg.len {
        for i in 16 {
            let at = offset + i * 4;
            w[i] = ((msg[at] as u32) << 24) | ((msg[at + 1] as u32) << 16)
                | ((msg[at + 2] as u32) << 8) | msg[at + 3];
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
        offset += 64;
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

fn catalog_digest(text: u8[:]) -> u8[>..] {
    let digest = sha256_bytes(text);
    let hex = "0123456789abcdef";
    var out: u8[>..] = [];
    for c in digest { out.push(hex[c / 16]); out.push(hex[c % 16]); }
    return out;
}

fn append_u64(out: u8[>..]&, value: u64) {
    if value == 0 { out.push('0'); return; }
    var digits: u8[32] = [0; 32];
    var n = 0;
    var v = value;
    while v > 0 {
        digits[n] = ('0' + (v % 10)) as u8;
        v /= 10;
        n++;
    }
    while n > 0 { n--; out.push(digits[n]); }
}

fn append_i64(out: u8[>..]&, value: i64) {
    if value < 0 {
        out.push('-');
        if value == -9223372036854775808 { out.append("9223372036854775808"); }
        else { append_u64(out, (-value) as u64); }
    } else { append_u64(out, value as u64); }
}

fn lua_quote(out: u8[>..]&, text: u8[:]) {
    out.push('"');
    for c in text {
        if c < 32 || c == 127 {
            out.push('\\');
            out.push('0' + c / 100);
            out.push('0' + (c / 10) % 10);
            out.push('0' + c % 10);
        } else if c == '"' || c == '\\' {
            out.push('\\'); out.push(c);
        } else { out.push(c); }
    }
    out.push('"');
}

fn lua_u64_literal(value: u64) -> u8[>..] {
    var out: u8[>..] = [];
    if value < 9007199254740992 {
        append_u64(out, value);
    } else {
        out.push('"'); append_u64(out, value); out.push('"');
    }
    return out;
}

fn lua_i64_literal(value: i64) -> u8[>..] {
    var out: u8[>..] = [];
    if value > -9007199254740992 && value < 9007199254740992 {
        append_i64(out, value);
    } else {
        out.push('"'); append_i64(out, value); out.push('"');
    }
    return out;
}

fn lua_string_literal(text: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    lua_quote(out, text);
    return out;
}

fn lua_map_literal(key: u8[:], value: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.push('{'); out.push('['); lua_quote(out, key); out.push(']'); out.push('='); lua_quote(out, value); out.push('}');
    return out;
}

fn lua_float_literal(out: u8[>..]&, value: f64) -> bool {
    if !is_finite(value) { return false; }
    var text: u8[>..] = [];
    json::format_number(text, value);
    let negative = value < 0.0 || (value == 0.0 && 1.0 / value < 0.0);
    var start = 0;
    if text.len > 0 && text[0] == '-' { start = 1; }
    var at = start;
    while at < text.len && text[at] != 'e' && text[at] != 'E' { at++; }
    let mantissa_end = at;
    var explicit_exp = 0;
    if at < text.len {
        at++;
        var sign: i64 = 1;
        if at < text.len && text[at] == '+' { at++; }
        else if at < text.len && text[at] == '-' { sign = -1; at++; }
        var exponent = 0;
        while at < text.len && text[at] >= '0' && text[at] <= '9' {
            exponent = exponent * 10 + (text[at] - '0');
            at++;
        }
        explicit_exp = sign * exponent;
    }
    var digits: u8[>..] = [];
    var int_digits = 0;
    var seen_dot = false;
    for i in start..mantissa_end {
        let c = text[i];
        if c == '.' { seen_dot = true; continue; }
        if c < '0' || c > '9' { return false; }
        digits.push(c);
        if !seen_dot { int_digits++; }
    }
    var first = 0;
    while first < digits.len && digits[first] == '0' { first++; }
    if first == digits.len {
        if negative { out.push('-'); }
        out.append("0.0");
        return true;
    }
    var last = digits.len;
    while last > first && digits[last - 1] == '0' { last--; }
    let sig = digits[first..last];
    let exponent = (int_digits - 1 - first) + explicit_exp;
    if negative { out.push('-'); }
    if exponent >= -4 && exponent < 16 {
        if exponent >= 0 {
            let whole = exponent + 1;
            if sig.len <= whole {
                out.append(sig);
                for i in whole - sig.len { out.push('0'); }
                out.append(".0");
            } else {
                out.append(sig[..whole]);
                out.push('.');
                out.append(sig[whole..]);
            }
        } else {
            out.append("0.");
            for i in -exponent - 1 { out.push('0'); }
            out.append(sig);
        }
    } else {
        out.push(sig[0]);
        if sig.len > 1 {
            out.push('.');
            out.append(sig[1..]);
        }
        out.push('e');
        var exp_value = exponent;
        if exp_value < 0 { out.push('-'); exp_value = -exp_value; }
        else { out.push('+'); }
        if exp_value < 10 { out.push('0'); }
        append_u64(out, exp_value as u64);
    }
    return true;
}

fn cell_literal(out: u8[>..]&, cell: Cell) {
    if cell.kind == 0 { out.append("nil"); }
    else if cell.kind == 1 { out.append(if cell.b { "true" } else { "false" }); }
    else if cell.kind == 2 { append_i64(out, cell.n); }
    else if cell.kind == 3 { append_u64(out, cell.u); }
    else if cell.kind == 4 { lua_quote(out, cell.text); }
    else { out.append(cell.text); }
}

fn lua_cells_literal(cells: Cell[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.push('{');
    for cell, i in cells { if i > 0 { out.push(','); } cell_literal(out, cell); }
    out.push('}');
    return out;
}

fn valid_digits(text: u8[:]) -> bool {
    if text.len == 0 { return false; }
    for c in text { if c < '0' || c > '9' { return false; } }
    return true;
}

fn valid_patch(text: u8[:]) -> bool {
    let parts = split(text, '.');
    if parts.len < 2 { return false; }
    for part in parts { if !valid_digits(part) { return false; } }
    return true;
}

fn valid_catalog_name(text: u8[:]) -> bool {
    if text.len == 0 { return false; }
    for c in text {
        if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_') { return false; }
    }
    return true;
}

fn valid_catalog_key(text: u8[:]) -> bool {
    for c in text {
        if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_') { return false; }
    }
    return true;
}

fn valid_digest(text: u8[:]) -> bool {
    if text.len != 64 { return false; }
    for c in text { if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) { return false; } }
    return true;
}

fn ascii_lower(text: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    for c in text { out.push(if c >= 'A' && c <= 'Z' { c + 32 } else { c }); }
    return out;
}

fn dataset_error(ds: Dataset&) -> u8[>..] {
    if !valid_patch(ds.build) { return "Invalid catalog build"; }
    if !valid_catalog_name(ds.name) || !valid_catalog_key(ds.key) {
        return str("Invalid catalog table or key: ", lua_string_literal(ds.name), ", ", lua_string_literal(ds.key));
    }
    if ds.count < 0 { return str("Invalid row count for ", ds.name); }
    if !valid_digest(ds.digest) { return str("Invalid table digest for ", ds.name); }
    return str("");
}

fn init(cat: Catalog&, directory: u8[:], build: u8[:], page_bytes: i64, expected: const u8[:][:], layout_digest: u8[:]) {
    cat.store.clear(); cat.directory.clear(); cat.build.clear(); cat.expected.clear();
    cat.layout_digest.clear(); cat.shards.clear(); cat.shard_index.clear();
    cat.outcomes.clear(); cat.outcome_index.clear(); cat.unindexed.clear();
    copy_text(cat.directory, directory);
    copy_text(cat.build, build);
    copy_text(cat.layout_digest, layout_digest);
    cat.page_bytes = page_bytes;
    cat.has_expected = expected.len > 0;
    for name in expected { cat.expected.push(name); }
}

fn ensure_directory(path: u8[:]) -> bool {
    if path.len == 0 || is_dir(path) { return true; }
    var current: u8[>..] = [];
    for c, i in path {
        current.push(c);
        if c == '/' && i > 0 {
            if !is_dir(current[..]) && !make_dir(current[..]) { return false; }
        }
    }
    return make_dir(current[..]) || is_dir(current[..]);
}

fn find_shard(cat: Catalog&, digest: u8[:]) -> i64 {
    for shard, i in cat.shards { if shard.digest == digest { return i; } }
    return -1;
}

fn remove_shard(cat: Catalog&, digest: u8[:]) {
    let at = find_shard(cat, digest);
    if at < 0 { return; }
    let i = at;
    cat.shards.remove_at(i);
    let ignored = cat.shard_index.remove(digest);
    cat.shard_index.clear();
    for shard, j in cat.shards { cat.shard_index.insert(shard.digest, j); }
}

fn store(cat: Catalog&, body: u8[:], out: u8[>..]&) -> u8[>..] {
    let data = str("return ", body);
    if data.len > cat.page_bytes { return str("A single row or table directory exceeds the module size budget"); }
    let digest = catalog_digest(data);
    if find_shard(cat, digest[..]) < 0 {
        if !ensure_directory(cat.directory[..]) { return str("Cannot create catalog directory: ", cat.directory[..]); }
        let path = str(cat.directory[..], "/", digest[..], ".lua");
        if !write_file(path, data) { return str("Incomplete catalog shard write: ", path); }
        let stored = keep(cat, digest[..]);
        let stored_path = keep(cat, path);
        cat.shard_index.insert(stored, cat.shards.len);
        cat.shards.push(Shard { stored, stored_path });
        out.append(stored);
        return str("");
    }
    out.append(cat.shards[find_shard(cat, digest[..])].digest);
    return str("");
}

fn record_issue(cat: Catalog&, name: u8[:], issue: CatalogIssue) -> u8[>..] {
    if cat.outcome_index.contains(name) { return str("Duplicate table outcome: ", name); }
    let code = match issue { Absent => 1, Unknown => 2, Error => 3 };
    let stored = keep(cat, name);
    cat.outcome_index.insert(stored, cat.outcomes.len);
    cat.outcomes.push(Outcome { stored, code });
    return str("");
}

fn record_dataset(cat: Catalog&, name: u8[:], ds: Dataset) -> u8[>..] {
    if cat.outcome_index.contains(name) { return str("Duplicate table outcome: ", name); }
    let invalid = dataset_error(ds);
    if invalid.len > 0 { return invalid; }
    if ds.name != name || ds.build != cat.build[..] || find_shard(cat, ds.digest) < 0 {
        return str("Dataset does not belong to this catalog: ", name);
    }
    let stored = keep(cat, name);
    let key = keep(cat, ds.key);
    let build = keep(cat, ds.build);
    let digest = keep(cat, ds.digest);
    let saved = Dataset { stored, digest, ds.count, key, build };
    cat.outcome_index.insert(stored, cat.outcomes.len);
    cat.outcomes.push(Outcome { stored, 0, saved });
    return str("");
}

fn fields_literal(out: u8[>..]&, values: const u8[:][:]) {
    out.push('{');
    for value, i in values { if i > 0 { out.push(','); } lua_quote(out, value); }
    out.push('}');
}

struct PartEntry { row: i64 = 0, key: const u8[:] = "", line: const u8[:] = "" }
struct Part { kind: i64 = 0, row: i64 = 0, key: const u8[:] = "", digest: const u8[:] = "" }

recursive fn emit_parts(cat: Catalog&, entries: PartEntry[:], kind: i64, out: Part[>..]&, error: u8[>..]&) {
    if entries.len == 0 { return; }
    var at = 0;
    while at < entries.len {
        let block_end = min(at + CATALOG_BLOCK_ROWS, entries.len);
        var size = 7;
        for entry in entries[at..block_end] { size += entry.line.len + 2; }
        if size > cat.page_bytes && block_end - at > 1 {
            let mid = at + (block_end - at) / 2;
            emit_parts(cat, entries[at..mid], kind, out, error);
            if error.len > 0 { return; }
            emit_parts(cat, entries[mid..block_end], kind, out, error);
            if error.len > 0 { return; }
        } else {
            var body: u8[>..] = [];
            body.push('{');
            for entry, j in entries[at..block_end] {
                if j > 0 { body.append(",\n"); }
                body.append(entry.line);
            }
            body.push('}');
            var digest: u8[>..] = [];
            let err = store(cat, body[..], digest);
            if err.len > 0 { error.append(err[..]); return; }
            let bound = entries[block_end - 1];
            if kind == 0 {
                out.push(Part { 0, bound.row, "", keep(cat, digest[..]) });
            } else {
                out.push(Part { 1, 0, keep(cat, bound.key), keep(cat, digest[..]) });
            }
        }
        at = block_end;
    }
}

const PART_ROW: i64 = 0;
const PART_KEY: i64 = 1;

root struct AddIds {
    keys:   const u8[:][>..]             = [],
    values: i64[>..]                     = [],
    bytes:  u8[>..]                      = [],
    index:  dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
}
root struct AddGroups {
    keys:   const u8[:][>..]             = [],
    heads:  i64[>..]                     = [],
    tails:  i64[>..]                     = [],
    values: i64[>..]                     = [],
    next:   i64[>..]                     = [],
    bytes:  u8[>..]                      = [],
    index:  dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
}

fn keep_bytes(bytes: u8[>..]&, text: u8[:]) -> const u8[:] {
    let at = bytes.len;
    bytes.append(text);
    return bytes[at..];
}

fn append_group_row(groups: AddGroups&, group: i64, row: i64) {
    let node = groups.values.len;
    groups.values.push(row);
    groups.next.push(-1);
    let tail = groups.tails[group];
    groups.next[tail] = node;
    groups.tails[group] = node;
}

fn add_group(groups: AddGroups&, key: u8[:], row: i64) {
    let at = groups.index.get(key);
    if at {
        append_group_row(groups, at, row);
        return;
    }
    let stored = keep_bytes(groups.bytes, key);
    let node = groups.values.len;
    groups.values.push(row);
    groups.next.push(-1);
    groups.index.insert(stored, groups.keys.len);
    groups.keys.push(stored);
    groups.heads.push(node);
    groups.tails.push(node);
}

fn index_id(ids: AddIds&, groups: AddGroups&, cell: Cell, number: i64) {
    var raw: u8[>..] = [];
    if cell.kind == 2 { append_i64(raw, cell.n); }
    else if cell.kind == 3 { append_u64(raw, cell.u); }
    else if cell.kind == 4 && cell.text.len > 0 { raw.append(cell.text); }
    else { add_group(groups, "", number - 1); return; }
    let at = ids.index.get(raw[..]);
    if at {
        let first = ids.values[at as i64] - 1;
        let seen = groups.index.get(raw[..]);
        if seen {
            append_group_row(groups, seen, number - 1);
        } else {
            let stored = keep_bytes(groups.bytes, raw[..]);
            let node0 = groups.values.len;
            groups.values.push(first);
            groups.next.push(-1);
            let node1 = groups.values.len;
            groups.values.push(number - 1);
            groups.next.push(-1);
            groups.next[node0] = node1;
            groups.index.insert(stored, groups.keys.len);
            groups.keys.push(stored);
            groups.heads.push(node0);
            groups.tails.push(node1);
        }
        ids.values[at as i64] = 0;
    } else {
        let stored = keep_bytes(ids.bytes, raw[..]);
        ids.index.insert(stored, ids.keys.len);
        ids.keys.push(stored);
        ids.values.push(number);
    }
}

fn ids_literal(ids: AddIds&) -> u8[>..] {
    var out: u8[>..] = [];
    out.push('{');
    for key, i in ids.keys {
        if i > 0 { out.push(','); }
        out.push('['); lua_quote(out, key); out.push(']'); out.push('=');
        append_i64(out, ids.values[i]);
    }
    out.push('}');
    return out;
}

fn groups_literal(groups: AddGroups&) -> u8[>..] {
    var out: u8[>..] = [];
    out.push('{');
    for g in groups.keys.len {
        if g > 0 { out.push(','); }
        out.push('['); lua_quote(out, groups.keys[g]); out.push(']'); out.push('=');
        out.push('{');
        var first = true;
        var node = groups.heads[g];
        while node >= 0 {
            if !first { out.push(','); }
            first = false;
            append_i64(out, groups.values[node]);
            node = groups.next[node];
        }
        out.push('}');
    }
    out.push('}');
    return out;
}

struct ColumnLink { field: const u8[:], table: const u8[:], offset: i64, key_id: const u8[:] }

fn directory_literal(fields: const u8[:][:], types: const u8[:][:], key: u8[:], count: i64, groups: AddGroups&, has_groups: bool, parts: Part[:], has_parts: bool, links: const ColumnLink[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.append("{[\"fields\"]="); fields_literal(out, fields);
    out.append(",[\"types\"]="); fields_literal(out, types);
    out.append(",[\"key\"]="); lua_quote(out, key);
    out.append(",[\"count\"]="); append_i64(out, count);
    out.append(",[\"links\"]={");
    for link, i in links {
        if i > 0 { out.push(','); }
        out.push('['); lua_quote(out, link.field); out.append("]={"); lua_quote(out, link.table);
        out.push(','); append_i64(out, link.offset); out.push(','); lua_quote(out, link.key_id); out.push('}');
    }
    out.push('}');
    if has_groups {
        out.append(",[\"unindexed\"]="); out.append(groups_literal(groups));
    }
    if has_parts {
        out.append(",[\"parts\"]={");
        var first_row = true;
        for part in parts {
            if part.kind != PART_ROW { continue; }
            if !first_row { out.push(','); }
            first_row = false;
            out.push('{'); append_i64(out, part.row); out.push(','); lua_quote(out, part.digest); out.push('}');
        }
        out.push('}');
        out.append(",[\"keyParts\"]={");
        var first_key = true;
        for part in parts {
            if part.kind != PART_KEY { continue; }
            if !first_key { out.push(','); }
            first_key = false;
            out.push('{'); lua_quote(out, part.key); out.push(','); lua_quote(out, part.digest); out.push('}');
        }
        out.push('}');
    }
    out.push('}');
    return out;
}

fn row_line(cells: Cell[:]) -> u8[>..] {
    var out: u8[>..] = [];
    out.push('{');
    for cell, i in cells { if i > 0 { out.push(','); } cell_literal(out, cell); }
    out.push('}');
    return out;
}

fn add_rows(cat: Catalog&, name: u8[:], fields: const u8[:][:], types: const u8[:][:], key: u8[:], flat: Cell[:], expected: i64, out: Dataset&, links: const ColumnLink[:] = []) -> u8[>..] {
    var key_column: i64 = -1;
    if key.len > 0 {
        for field, i in fields { if field == key { key_column = i; break; } }
        if key_column < 0 { return str("Unexpected field count in row 0"); }
    }
    if fields.len == 0 && flat.len > 0 { return str("Unexpected field count in row 0"); }
    if fields.len > 0 && flat.len % fields.len != 0 { return str("Unexpected field count in row ", flat.len / fields.len); }
    let total = if fields.len == 0 { 0 } else { flat.len / fields.len };
    var ids = AddIds {};
    var groups = AddGroups {};
    var lines:      PartEntry[>..] = [];
    var parts:      Part[>..]      = [];
    var line_bytes: u8[>..]        = [];
    var size:       i64            = 0;
    var count:      i64            = 0;
    for ri in total {
        count = ri + 1;
        let start = ri * fields.len;
        let row_cells = flat[start..start + fields.len];
        if key_column >= 0 { index_id(ids, groups, row_cells[key_column], count); }
        let line = row_line(row_cells);
        let stored_line = keep_bytes(line_bytes, line[..]);
        lines.push(PartEntry { count, "", stored_line });
        size += stored_line.len + 2;
        if count % CATALOG_BLOCK_ROWS == 0 && size >= cat.page_bytes {
            var entries: PartEntry[>..] = [];
            let start_row = count - lines.len + 1;
            for entry, j in lines { entries.push(PartEntry { start_row + j, "", entry.line }); }
            var emit_error: u8[>..] = [];
            emit_parts(cat, entries[..], PART_ROW, parts, emit_error);
            if emit_error.len > 0 { return emit_error; }
            lines.clear();
        }
    }
    if expected >= 0 && count != expected { return str(name, ": decoded row count differs from the DAT header"); }
    let has_groups = groups.keys.len > 0;
    var directory = directory_literal(fields, types, key, count, groups, has_groups, parts[..], false, links);
    var inline: u8[>..] = [];
    if size < cat.page_bytes {
        var body: u8[>..] = [];
        body.append(directory[..directory.len - 1]);
        body.append(",[\"rows\"]={");
        for entry, j in lines {
            if j > 0 { body.push(','); body.push('\n'); }
            body.append(entry.line);
        }
        body.append("},[\"ids\"]=");
        body.append(ids_literal(ids));
        body.push('}');
        if 7 + body.len <= cat.page_bytes { inline.append(body[..]); }
    }
    var digest: u8[>..] = [];
    if inline.len > 0 {
        let err = store(cat, inline[..], digest);
        if err.len > 0 { return err; }
    } else {
        if lines.len > 0 {
            var entries: PartEntry[>..] = [];
            let start_row = count - lines.len + 1;
            for entry, j in lines { entries.push(PartEntry { start_row + j, "", entry.line }); }
            var emit_error: u8[>..] = [];
            emit_parts(cat, entries[..], PART_ROW, parts, emit_error);
            if emit_error.len > 0 { return emit_error; }
            lines.clear();
        }
        var key_entries: PartEntry[>..] = [];
        var key_lines:   u8[>..]        = [];
        var order:       i64[>..]       = [];
        for i in ids.keys.len { order.push(i); }
        sort(order) { a, b => compare(ids.keys[a], ids.keys[b]) < 0 };
        for oi in order {
            let id = oi;
            var line: u8[>..] = [];
            line.push('['); lua_quote(line, ids.keys[id]); line.append("]=");
            append_i64(line, ids.values[id]);
            let stored_line = keep_bytes(key_lines, line[..]);
            key_entries.push(PartEntry { 0, ids.keys[id], stored_line });
        }
        var key_error: u8[>..] = [];
        emit_parts(cat, key_entries[..], PART_KEY, parts, key_error);
        if key_error.len > 0 { return key_error; }
        directory = directory_literal(fields, types, key, count, groups, has_groups, parts[..], true, links);
        let err2 = store(cat, directory[..], digest);
        if err2.len > 0 { return err2; }
    }
    let owned_digest = keep(cat, digest[..]);
    var ds = Dataset { keep(cat, name), owned_digest, count, keep(cat, key), keep(cat, cat.build[..]) };
    let err = record_dataset(cat, name, ds);
    if err.len > 0 { return err; }
    if has_groups {
        let table_name = keep(cat, name);
        for g in groups.keys.len {
            let group_key = keep(cat, groups.keys[g]);
            var node = groups.heads[g];
            while node >= 0 {
                cat.unindexed.push(UnindexedRow { table_name, group_key, groups.values[node] });
                node = groups.next[node];
            }
        }
    }
    out = ds;
    return str("");
}

fn unindexed_rows(cat: Catalog&, table: u8[:], key: u8[:]) -> i64[>..] {
    var out: i64[>..] = [];
    for item in cat.unindexed {
        if item.table == table && item.key == key { out.push(item.row); }
    }
    return out;
}

fn datasets_literal_entry(out: u8[>..]&, ds: Dataset) {
    out.append("\n[\"");
    out.append(ds.name);
    out.append("\"]={");
    lua_quote(out, ds.digest);
    out.push(',');
    append_i64(out, ds.count);
    out.append(",");
    lua_quote(out, ds.key);
    out.push(',');
    lua_quote(out, ds.build);
    out.append("},");
}

fn available_lower(cat: Catalog&, lower: u8[:]) -> bool {
    for outcome in cat.outcomes {
        if outcome.issue != 0 && ascii_lower(outcome.name) == lower { return true; }
    }
    return false;
}

fn collect_retained(cat: Catalog&, previous: Manifest&, out: Dataset[>..]&) {
    out.clear();
    for ds in previous.datasets {
        if available_lower(cat, ascii_lower(ds.name)) { out.push(ds); }
    }
}

fn collect_tables(cat: Catalog&, out: Dataset[>..]&) {
    out.clear();
    for outcome in cat.outcomes { if outcome.issue == 0 { out.push(outcome.dataset); } }
}

fn manifest(cat: Catalog&, previous: Manifest&) -> u8[>..] {
    var retained: Dataset[>..] = [];
    collect_retained(cat, previous, retained);
    var tables: Dataset[>..] = [];
    collect_tables(cat, tables);
    for old in retained {
        if !(any(tables) { it.name == old.name }) { tables.push(old); }
    }
    sort(tables) { x, y => compare(x.name, y.name) < 0 };
    var body: u8[>..] = [];
    body.append("return {format=1,build=");
    lua_quote(body, cat.build[..]);
    body.append(",tables={");
    for ds in tables { datasets_literal_entry(body, ds); }
    body.append("\n}}");
    var out: u8[>..] = [];
    out.append("-- PyPoE ");
    out.append(catalog_digest(body[..]));
    out.push('\n');
    out.append(body[..]);
    return out;
}

fn manifest_header(line: u8[:], build: u8[>..]&) -> bool {
    let prefix = "return {format=1,build=\"";
    let suffix = "\",tables={";
    if !starts_with(line, prefix) || !ends_with(line, suffix) || line.len < prefix.len + suffix.len { return false; }
    let content = line[prefix.len..line.len - suffix.len];
    if !valid_patch(content) { return false; }
    build.append(content);
    return true;
}

fn parse_lua_string(line: u8[:], start: i64, out: u8[>..]&, next: i64&) -> bool {
    if start >= line.len || line[start] != '"' { return false; }
    var at = start + 1;
    while at < line.len {
        let c = line[at];
        if c == '"' { next = at + 1; return true; }
        if c == '\n' || c == '\r' || c == '\\' { return false; }
        out.push(c);
        at++;
    }
    return false;
}

fn parse_entry_fields(line: u8[:], name: u8[>..]&, digest: u8[>..]&, key: u8[>..]&, build: u8[>..]&, count_out: i64&) -> u8[>..] {
    let bad = "Unrecognized table entry in existing catalog";
    name.clear(); digest.clear(); key.clear(); build.clear();
    if !starts_with(line, "[\"") { return str(bad); }
    let close = find(line[2..], "\"]={");
    if close < 0 { return str(bad); }
    let parsed_name = line[2..2 + close];
    if !valid_catalog_name(parsed_name) { return str(bad); }
    name.append(parsed_name);
    var at = 2 + close + 4;
    if !parse_lua_string(line, at, digest, at) { return str(bad); }
    if at >= line.len || line[at] != ',' { return str(bad); }
    at++;
    let count_start = at;
    while at < line.len && line[at] >= '0' && line[at] <= '9' { at++; }
    if at == count_start || at >= line.len || line[at] != ',' { return str(bad); }
    let count, ok = parse_int(line[count_start..at]);
    if !ok { return str(bad); }
    at++;
    if !parse_lua_string(line, at, key, at) { return str(bad); }
    if at >= line.len || line[at] != ',' { return str(bad); }
    at++;
    if !parse_lua_string(line, at, build, at) { return str(bad); }
    if at + 2 != line.len || line[at] != '}' || line[at + 1] != ',' { return str(bad); }
    let ds = Dataset { name[..], digest[..], count, key[..], build[..] };
    let invalid = dataset_error(ds);
    if invalid.len > 0 { return invalid; }
    count_out = count;
    return str("");
}

fn store_matches(store: u8[>..]&, a: i64, b: i64, len: i64) -> bool {
    if a + len > store.len || b + len > store.len || a < 0 || b < 0 { return false; }
    for i in len { if store[a + i] != store[b + i] { return false; } }
    return true;
}

fn read_manifest(text: u8[:], out: Manifest&) -> u8[>..] {
    let marker, body, more = split_once(text, '\n');
    if !more { return str("Existing catalog is edited or uses a different reader format"); }
    if marker != str("-- PyPoE ", catalog_digest(body)) { return str("Existing catalog is edited or uses a different reader format"); }
    let lines = split(body, '\n');
    if lines.len < 2 || lines[lines.len - 1] != "}}" { return str("Existing catalog is edited or uses a different reader format"); }
    var build: u8[>..] = [];
    if !manifest_header(lines[0], build) { return str("Existing catalog is edited or uses a different reader format"); }
    var name_at:   i64[>..] = []; var name_len: i64[>..] = [];
    var digest_at: i64[>..] = []; var key_at: i64[>..] = []; var key_len: i64[>..] = [];
    var build_at:  i64[>..] = []; var build_len: i64[>..] = [];
    var counts:    i64[>..] = [];
    var lower_at:  i64[>..] = []; var lower_len: i64[>..] = [];
    for li in 1..lines.len - 1 {
        var name:  u8[>..] = []; var digest: u8[>..] = []; var key: u8[>..] = []; var entry_build: u8[>..] = [];
        var count: i64     = 0;
        let err = parse_entry_fields(lines[li], name, digest, key, entry_build, count);
        if err.len > 0 { return err; }
        let lower = ascii_lower(name[..]);
        let lstart = out.store.len;
        out.store.append(lower[..]);
        let llen = lower.len;
        let entry_index = counts.len;
        for j in entry_index {
            if lower_len[j] == llen && store_matches(out.store, lstart, lower_at[j], llen) {
                return str("Duplicate table entry in existing catalog: ", name[..]);
            }
        }
        lower_at.push(lstart); lower_len.push(llen);
        name_at.push(out.store.len); name_len.push(name.len); out.store.append(name[..]);
        digest_at.push(out.store.len); out.store.append(digest[..]);
        key_at.push(out.store.len); key_len.push(key.len); out.store.append(key[..]);
        build_at.push(out.store.len); build_len.push(entry_build.len); out.store.append(entry_build[..]);
        counts.push(count);
    }
    // out.store no longer grows, so the dataset views stay valid.
    for i in counts.len {
        let ds = Dataset {
            out.store[name_at[i]..name_at[i] + name_len[i]],
            out.store[digest_at[i]..digest_at[i] + 64],
            counts[i],
            out.store[key_at[i]..key_at[i] + key_len[i]],
            out.store[build_at[i]..build_at[i] + build_len[i]],
        };
        out.datasets.push(ds);
    }
    return str("");
}

fn find_dataset(items: Dataset[:], name: u8[:]) -> i64 {
    for item, i in items { if item.name == name { return i; } }
    return -1;
}

fn coverage_text(cat: Catalog&, tables: i64, absent: i64, rows: i64, shards: i64) -> u8[>..] {
    var seen:        dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {};
    var table_count: i64                           = 0;
    for item in cat.unindexed {
        if !seen.contains(item.table) { seen.insert(item.table, true); table_count++; }
    }
    return str("CatalogCoverage(tables=", tables, ", absent=", absent, ", rows=", rows, ", shards=", shards,
        ", unindexed_tables=", table_count, ", unindexed_rows=", cat.unindexed.len, ")");
}

fn check_audit(cat: Catalog&, index_digest: u8[:]) -> u8[>..] {
    let build = cat.build[..];
    if build != "1.0.0.4.3" && build != "1.0.0.5.2" { return str(""); }
    let expected_index = if build == "1.0.0.4.3" { "5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4" } else { "9602bed98e9179312edc077a0920d33fc4bb345caf34ca7cfb77f8a6d275f983" };
    let expected_layout = if build == "1.0.0.4.3" { "55b061030c262a27cb9f810198b6ede05e515ae45fe2905e025f2b0b6d72130a" } else { "6d1d5dbdc186ffdd393a39839fb0631960a761241ced62d9ab407c6d27096bd0" };
    if index_digest != expected_index { return str("Bundle index differs from the audited ", build, " client"); }
    if cat.layout_digest[..] != expected_layout { return str("Physical schema differs from the reviewed ", build, " layout"); }
    var tables: i64 = 0; var absent: i64 = 0; var rows: i64 = 0;
    for outcome in cat.outcomes {
        if outcome.issue == 0 { tables++; rows += outcome.dataset.count; }
        else if outcome.issue == 1 { absent++; }
    }
    let actual = coverage_text(cat, tables, absent, rows, cat.shards.len);
    if build == "1.0.0.4.3" {
        let expected = "CatalogCoverage(tables=1107, absent=302, rows=1019943, shards=2130, unindexed_tables=18, unindexed_rows=5402)";
        if actual != expected { return str("Incomplete catalog for ", build, ": expected ", expected, ", found ", actual); }
    } else {
        let expected = "CatalogCoverage(tables=1107, absent=302, rows=1020386, shards=2131, unindexed_tables=18, unindexed_rows=5402)";
        if actual != expected { return str("Incomplete catalog for ", build, ": expected ", expected, ", found ", actual); }
    }
    return str("");
}

fn check_required_shards(cat: Catalog&, root_digests: const u8[:][:], root_counts: i64[:]) -> u8[>..] {
    var required:      dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {};
    var required_list: const u8[:][>..]              = [];
    for digest, i in root_digests {
        let stored = keep(cat, digest);
        if !required.contains(stored) { required.insert(stored, true); required_list.push(stored); }
    }
    var refs: const u8[:][>..] = [];
    for shard in cat.shards {
        var payload: u8[>..] = [];
        if !read_file(shard.path, payload) { return str("Unreadable catalog shard ", shard.digest); }
        if catalog_digest(payload[..]) != shard.digest { return str("Corrupt catalog shard ", shard.digest); }
        var count: i64 = -1;
        for digest, i in root_digests { if digest == shard.digest { count = root_counts[i]; break; } }
        if count >= 0 {
            let persistent = keep(cat, payload[..]);
            refs.clear();
            let err = referenced_shards(persistent, count, refs);
            if err.len > 0 { return err; }
            for ref in refs {
                let stored = keep(cat, ref);
                if !required.contains(stored) { required.insert(stored, true); required_list.push(stored); }
            }
        }
    }
    for shard in cat.shards {
        if !required.contains(shard.digest) { return str("Missing or unreferenced catalog shards: ", shard.digest); }
    }
    for digest in required_list {
        if find_shard(cat, digest) < 0 { return str("Missing or unreferenced catalog shards: ", digest); }
    }
    return str("");
}

fn validate_release(cat: Catalog&, previous: Manifest&, build: u8[:], index_digest: u8[:], out: ReleaseResult&) -> u8[>..] {
    if build != cat.build[..] { return str("Catalog and release builds differ"); }
    if !valid_digest(index_digest) { return str("Missing or invalid bundle index digest"); }
    if !cat.has_expected || cat.expected.len != cat.outcomes.len { return str("Catalog does not account for every discovered table"); }
    for expected_name in cat.expected {
        var found = false;
        for outcome in cat.outcomes { if outcome.name == expected_name { found = true; break; } }
        if !found { return str("Catalog does not account for every discovered table"); }
    }
    var lower_seen: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {};
    for outcome in cat.outcomes {
        let lower = keep(cat, ascii_lower(outcome.name));
        if lower_seen.contains(lower) { return str("Duplicate table names in catalog"); }
        lower_seen.insert(lower, true);
    }
    var retained: Dataset[>..] = [];
    collect_retained(cat, previous, retained);
    var covered: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {};
    for ds in retained { covered.insert(keep(cat, ascii_lower(ds.name)), true); }
    var missing: const u8[:][>..] = [];
    for outcome in cat.outcomes {
        if outcome.issue == 2 || outcome.issue == 3 {
            if !covered.contains(ascii_lower(outcome.name)) { missing.push(outcome.name); }
        }
    }
    sort(missing) { x, y => compare(x, y) < 0 };
    if missing.len > 0 {
        var text: u8[>..] = [];
        for name, i in missing { if i > 0 { text.append(", "); } text.append(name); }
        return str("Unreadable tables without a prior version: ", text[..]);
    }
    var tables: Dataset[>..] = [];
    collect_tables(cat, tables);
    if tables.len == 0 { return str("Missing catalog table directories"); }
    for ds in tables { if find_shard(cat, ds.digest) < 0 { return str("Missing catalog table directories"); } }
    let audit = check_audit(cat, index_digest);
    if audit.len > 0 { return audit; }
    var root_digests: const u8[:][>..] = [];
    var root_counts:  i64[>..]         = [];
    for ds in tables { root_digests.push(keep(cat, ds.digest)); root_counts.push(ds.count); }
    let shard_error = check_required_shards(cat, root_digests[..], root_counts[..]);
    if shard_error.len > 0 { return shard_error; }
    let text = manifest(cat, previous);
    var roundtrip = Manifest {};
    let parse_error = read_manifest(text[..], roundtrip);
    if parse_error.len > 0 { return parse_error; }
    var expected_tables: Dataset[>..] = [];
    expected_tables.append(retained[..]);
    for ds in tables { if !(any(expected_tables) { it.name == ds.name }) { expected_tables.push(ds); } }
    if roundtrip.datasets.len != expected_tables.len { return str("Catalog manifest failed its round trip"); }
    for ds in expected_tables {
        let at = find_dataset(roundtrip.datasets[..], ds.name);
        if at < 0 { return str("Catalog manifest failed its round trip"); }
        let other = roundtrip.datasets[at];
        if other.digest != ds.digest || other.count != ds.count || other.key != ds.key || other.build != ds.build {
            return str("Catalog manifest failed its round trip");
        }
    }
    out.text.append(text[..]);
    out.retained.append(retained[..]);
    for shard in cat.shards { out.shards.push(shard); }
    return str("");
}
