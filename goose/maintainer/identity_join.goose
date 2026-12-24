namespace maintainer;
import std;
import dictionary;
import source from "../source";

// Exact source-local identities. A source is an already validated artifact
// declaration, not authentication or a completeness/currentness assertion.
// Repeated loci on one record do not turn it into multiple candidates.
const identity_max_records = 2000000;
const identity_max_sources = 4096;
const identity_max_bytes = 128 * 1024 * 1024;
struct IdentitySource { scope: const u8[:], artifact: const u8[:], sha256: const u8[:] }
struct IdentityRecord { source: i32, key: const u8[:], record: const u8[:], ordinal: i64, first: i32 = -1, last: i32 = -1, next: i32 = -1, held: bool = false, owner: const u8[:] = "", }
struct IdentityOccurrence { locator: const u8[:], next: i32 = -1 }
struct IdentityChain { first: i32, last: i32 }
enum IdentityStatus { Missing, Unique, Ambiguous, Held, Invalid }
enum IdentityOwnerStatus { Unavailable, DistinctNamespaces, Agreement, Conflict, Invalid }
struct IdentityMatch { status: IdentityStatus, record: i32 = -1, count: i32 = 0 }
root struct IdentityIndex {
    sources:         IdentitySource[>..]                    = [], records: IdentityRecord[>..] = [], occurrences: IdentityOccurrence[>..] = [], arena: u8[>..] = [],
    source_keys:     dictionary<const u8[:], bool>          = dictionary<const u8[:], bool> {},
    scopes:          dictionary<const u8[:], bool>          = dictionary<const u8[:], bool> {},
    record_keys:     dictionary<const u8[:], i32>           = dictionary<const u8[:], i32> {},
    by_identity:     dictionary<const u8[:], IdentityChain> = dictionary<const u8[:], IdentityChain> {},
    occurrence_keys: dictionary<const u8[:], bool>          = dictionary<const u8[:], bool> {},
    page_keys:       dictionary<const u8[:], bool>          = dictionary<const u8[:], bool> {},
    failed:          bool                                   = false,
}
fn identity_text(v: u8[:]) -> bool {
    return v.len > 0 && v.len <= 4096 && trim(v) == v && source::valid_utf8(v) && !starts_with(v, [0xef as u8, 0xbb, 0xbf]) &&
        !(any(v) { it < 32 || it == 127 });
}
fn identity_kind_valid(kind: u8[:]) -> bool {
    return kind.len > 0 && kind.len <= 128 && all(kind) { ascii::is_alnum(it) || it == '_' || it == '-' };
}
fn identity_key_valid(key: u8[:]) -> bool {
    let kind, id, typed = split_once(key, ':');
    return typed && identity_kind_valid(kind) && identity_text(id);
}
fn identity_save(index: IdentityIndex&, v: u8[:]) -> const u8[:] {
    let at = index.arena.len; index.arena.append(v); return index.arena[at..];
}
fn identity_source(index: IdentityIndex&, scope: u8[:], artifact: u8[:], sha256: u8[:]) -> i32 {
    if index.failed || index.sources.len >= identity_max_sources || !identity_text(scope) || !identity_text(artifact) || !source::valid_sha256(sha256) ||
       index.arena.len > identity_max_bytes - scope.len - artifact.len - sha256.len - 1 {
        index.failed = true; return -1;
    }
    let key = str(scope, "\t", artifact);
    if index.source_keys.contains(key) { index.failed = true; return -1; }
    let stored = identity_save(index, key); index.source_keys.insert(stored, true);
    index.scopes.insert(stored[..scope.len], true);
    let at = index.sources.len as i32;
    index.sources.push(IdentitySource { stored[..scope.len], stored[scope.len + 1..], identity_save(index, sha256) });
    return at;
}
fn identity_add(index: IdentityIndex&, src: i32, key: u8[:], record: u8[:], locator: u8[:], ordinal: i64, held: bool = false, owner: u8[:] = "") -> bool {
    if index.failed || src < 0 || src >= index.sources.len || ordinal < 0 || !identity_key_valid(key) || !identity_text(record) || !identity_text(locator) || (owner.len > 0 && !identity_key_valid(owner)) ||
        index.arena.len > identity_max_bytes - key.len - record.len - locator.len - owner.len - 64 {
        index.failed = true; return false;
    }
    let local = str(src, "\t", record); let prior = index.record_keys.get(local);
    var at = 0 as i32;
    if prior {
        at = prior; let row .= index.records[at];
        if row.key != key || row.ordinal != ordinal || (owner.len > 0 && row.owner.len > 0 && row.owner != owner) { index.failed = true; return false; }
        if row.owner.len == 0 && owner.len > 0 { row.owner = identity_save(index, owner); }
        row.held = row.held || held;
    } else {
        if index.records.len >= identity_max_records { index.failed = true; return false; }
        at = index.records.len as i32;
        let stored = identity_save(index, local);
        let chain = index.by_identity.get(key);
        let exact = if chain { index.records[chain.first].key } else { identity_save(index, key) };
        index.records.push(IdentityRecord { source: src, key: exact, record: stored[local.len - record.len..], ordinal: ordinal, held: held, owner: identity_save(index, owner) });
        index.record_keys.insert(stored, at);
        if chain { index.records[chain.last].next = at; chain.last = at; }
        else { index.by_identity.insert(exact, IdentityChain { at, at }); }
    }
    let occurrence = str(at, "\t", locator);
    if index.occurrence_keys.contains(occurrence) { return true; }
    if index.occurrences.len >= identity_max_records { index.failed = true; return false; }
    let stored = identity_save(index, occurrence);
    index.occurrence_keys.insert(stored, true);
    let i = index.occurrences.len as i32; let row .= index.records[at];
    index.occurrences.push(IdentityOccurrence { stored[occurrence.len - locator.len..] });
    if row.last < 0 { row.first = i; } else { index.occurrences[row.last].next = i; }
    row.last = i;
    return true;
}
fn identity_records<F>(index: IdentityIndex&, scope: u8[:], key: u8[:]) -> bool {
    if index.failed || !index.scopes.contains(scope) || !identity_key_valid(key) { return false; }
    let hit = index.by_identity.get(key);
    if hit {
        var i = hit.first;
        while i >= 0 {
            let row = index.records[i];
            if index.sources[row.source].scope == scope { F(i); }
            i = row.next;
        }
    }
    return true;
}
fn identity_lookup(index: IdentityIndex&, scope: u8[:], key: u8[:]) -> IdentityMatch {
    var count = 0 as i32; var at = -1 as i32;
    let valid = identity_records(index, scope, key) { i => count++; at = i; };
    if !valid { return IdentityMatch { IdentityStatus.Invalid }; }
    if count == 0 { return IdentityMatch { IdentityStatus.Missing }; }
    if count != 1 { return IdentityMatch { status: IdentityStatus.Ambiguous, count: count }; }
    return IdentityMatch { if index.records[at].held { IdentityStatus.Held } else { IdentityStatus.Unique }, at, count };
}
fn identity_evidence<F>(index: IdentityIndex&, record: i32) -> bool {
    if index.failed || record < 0 || record >= index.records.len { return false; }
    var at = index.records[record].first;
    while at >= 0 { let e = index.occurrences[at]; F(e); at = e.next; }
    return true;
}

// Optional second witness is comparable only within the same declared typed
// owner namespace. A mismatch is a review observation, not an authority rule.
fn identity_compare(index: IdentityIndex&, left: i32, right: i32) -> IdentityOwnerStatus {
    if index.failed || left < 0 || left >= index.records.len || right < 0 || right >= index.records.len { return IdentityOwnerStatus.Invalid; }
    let a = index.records[left]; let b = index.records[right];
    if a.key != b.key { return IdentityOwnerStatus.Invalid; }
    if a.owner.len == 0 || b.owner.len == 0 { return IdentityOwnerStatus.Unavailable; }
    let ak, aid, ap = split_once(a.owner, ':'); let bk, bid, bp = split_once(b.owner, ':');
    if ak != bk { return IdentityOwnerStatus.DistinctNamespaces; }
    return if aid == bid { IdentityOwnerStatus.Agreement } else { IdentityOwnerStatus.Conflict };
}
