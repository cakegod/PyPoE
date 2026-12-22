namespace release;
import std;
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
