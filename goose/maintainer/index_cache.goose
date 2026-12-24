namespace maintainer;
import std;
import binary;
import dictionary;
import profiling;
import source;

// A local optimization, never an authenticated source. Cache version changes
// when scanner contracts change; callers additionally pin their build key.
const index_magic = "PMIDXV3\n";
const index_max = 256 * 1024 * 1024;
const index_window = 8 * 1024 * 1024;
const index_record_bytes = 108;
enum IndexResult { Hit, Extracted, Invalid }
struct IndexRecord {
    pageid:  i64, revision: i64, ns: i32, bytes: i32, lines: i32,
    offset:  i64, length: i32, title_at: i32 = 0, title_len: i32 = 0, model_at: i32 = 0, model_len: i32 = 0,
    content: u8[32], proof: u8[32],
}
root struct IndexCache {
    records:   IndexRecord[>..]             = [], names: u8[>..] = [],
    titles:    dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    revisions: dictionary<i64, bool>        = dictionary<i64, bool> {},
    ids:       dictionary<i64, bool>        = dictionary<i64, bool> {},
    key:       u8[>..]                      = [], path: u8[>..] = [], window: u8[>..] = [], window_at: i64 = -1, window_bytes: i64 = 0, evidence_bytes: i64 = 0, valid: bool = false,
}
root struct IndexBuild {
    records:   IndexRecord[>..]             = [], names: u8[>..] = [],
    titles:    dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    revisions: dictionary<i64, bool>        = dictionary<i64, bool> {},
    ids:       dictionary<i64, bool>        = dictionary<i64, bool> {},
    facts:     profiling::Facts             = profiling::Facts {}, evidence: u8[>..] = [], key: u8[>..] = [],
}
fn index_key_valid(key: u8[:]) -> bool {
    return key.len > 0 && key.len <= 256 && source::valid_utf8(key) && clean_field(key);
}
fn index_title<T>(e: T&, r: IndexRecord) -> const u8[:] { return e.names[r.title_at..r.title_at + r.title_len]; }
fn index_model<T>(e: T&, r: IndexRecord) -> const u8[:] { return e.names[r.model_at..r.model_at + r.model_len]; }
fn index_identity(title: u8[:], ns: i64, id: i64, revision: i64, model: u8[:]) -> bool {
    return id >= 0 && revision > 0 && corpus_namespace(ns) && wiki_api_title(ns, title) && wiki_title(title) == title &&
        source::valid_utf8(title) && corpus_model_valid(model);
}
fn index_unique<T>(e: T&, title: u8[:], id: i64, revision: i64) -> bool {
    return e.records.len < corpus_max_pages && !e.titles.contains(title) && !e.revisions.contains(revision) && (id == 0 || !e.ids.contains(id));
}
fn index_store<T>(e: T&, var r: IndexRecord, title: u8[:], model: u8[:]) {
    r.title_at = e.names.len as i32; r.title_len = title.len as i32; e.names.append(title);
    r.model_at = e.names.len as i32; r.model_len = model.len as i32; e.names.append(model);
    e.titles.insert(e.names[r.title_at..r.title_at + r.title_len], e.records.len as i32);
    e.revisions.insert(r.revision, true); if r.pageid > 0 { e.ids.insert(r.pageid, true); } e.records.push(r);
}
// All cached occurrences are validated as an ordered evidence partition,
// including exactly one revision witness, matching page/revision/line bounds
// and claim spelling. Reconstruct facts from proof, never a separate cache.
fn index_partition<F>(proof: u8[:], title: u8[:], revision: i64, lines: i64) -> bool {
    if proof.len == 0 || proof.len > index_max || !plan_text(proof, true) { return false; }
    let metadata = str("Page:", title, "\trevision\t=", revision, "\t", title, "\t", revision, "\t0\tdirect");
    var rest: const u8[:] = proof; var first = true; var count = 0;
    while rest.len > 0 {
        let row, tail, more = split_once(rest, '\n'); rest = tail;
        let fields = split(row, '\t'); if fields.len != 7 || row.len > max_row_bytes + 1024 || count >= max_fact_rows { return false; }
        if fields[3] != title || canonical_natural(fields[4]) != revision || !contains(["direct", "candidate", "unresolved"], fields[6]) { return false; }
        let line = canonical_natural(fields[5]);
        if first { if row != metadata { return false; } first = false; }
        else if line <= 0 || line > lines || (starts_with(fields[0], "Page:") && fields[1] == "revision") { return false; }
        let size = fields[0].len + fields[1].len + fields[2].len + 2; let entity, relation, target, valid = plan_triple(row[..size]);
        if !valid || (fields[6] == "direct" && starts_with(entity, "Page:") && entity[5..] != title) { return false; }
        F(row[..size]); count++;
    }
    return !first;
}
fn index_cache_read_table(c: IndexCache&, manifest: u8[:], key: u8[:]) -> bool {
    if c.valid || c.records.len > 0 || !index_key_valid(key) || manifest.len < 24 + index_record_bytes + 32 ||
       manifest.len > index_max || !starts_with(manifest, index_magic) { return false; }
    let body = manifest[..manifest.len - 32]; if source::sha256_bytes(body) != manifest[body.len..] { return false; }
    let nkey: i64 = binary::u32le(body, 8); let count: i64 = binary::u32le(body, 12); let size, ok = binary::read_i64le(body, 16);
    if !ok || size <= 0 || size > index_max || nkey != key.len || count <= 0 || count > corpus_max_pages || 24 + nkey + count * index_record_bytes > body.len ||
       body[24..24 + nkey] != key { return false; }
    var at = 24 + nkey; var covered = 0;
    for i in count {
        if at > body.len - index_record_bytes { return false; }
        let id, a = binary::read_i64le(body, at); let revision, b = binary::read_i64le(body, at + 8);
        let ns: i64 = binary::u32le(body, at + 16); let bytes: i64 = binary::u32le(body, at + 20); let lines: i64 = binary::u32le(body, at + 24);
        let offset, d = binary::read_i64le(body, at + 28); let len: i64 = binary::u32le(body, at + 36);
        let title_len: i64 = binary::u16le(body, at + 40); let model_len: i64 = binary::u16le(body, at + 42);
        let title_at = at + index_record_bytes; let model_at = title_at + title_len; let end = model_at + model_len;
        if !a || !b || !d || bytes > corpus_max_page || lines < 1 || lines > bytes + 1 || offset != covered || len <= 0 || len > size - covered ||
           title_len > 512 || model_len > 128 || end > body.len { return false; }
        let title = body[title_at..model_at]; let model = body[model_at..end];
        if !index_identity(title, ns, id, revision, model) || !index_unique(c, title, id, revision) { return false; }
        var digest: u8[32] = [0; 32]; digest[..].copy_from(body[at + 44..at + 76]); var proof: u8[32] = [0; 32]; proof[..].copy_from(body[at + 76..at + 108]);
        index_store(c, IndexRecord { pageid: id, revision: revision, ns: ns as i32, bytes: bytes as i32, lines: lines as i32,
             offset: offset, length: len as i32, content: digest, proof: proof }, title, model);
        covered += len; at = end;
    }
    if at != body.len || covered != size { return false; }
    c.evidence_bytes = size; c.key.append(key); return true;
}
fn index_cache_load_file(c: IndexCache&, manifest: u8[:], path: u8[:], key: u8[:]) -> bool {
    if !index_cache_read_table(c, manifest, key) { return false; }
    var end = str(""); if path.len == 0 || read_file(path, c.evidence_bytes - 1, 2, end) != 1 { return false; }
    c.path.append(path); c.valid = true; return true;
}
fn index_reuse(c: IndexCache&, r: IndexRecord, title: u8[:], revision: i64, lines: i64, proof: u8[>..]&, facts: u8[>..]&) -> bool {
    if c.window_at < 0 || r.offset < c.window_at || r.offset - c.window_at > c.window_bytes - r.length {
        // Never shrink a cache arena that a caller's source callback might
        // borrow through a root reference. Refill one bounded local buffer.
        c.window_at = -1; c.window_bytes = 0;
        let bytes = min(c.evidence_bytes - r.offset, max(index_window, r.length)); var chunk = str("");
        if read_file(c.path, r.offset, bytes, chunk) != bytes { return false; }
        if c.window.len < chunk.len { c.window.append(chunk[c.window.len..]); }
        c.window[..chunk.len].copy_from(chunk); c.window_at = r.offset; c.window_bytes = chunk.len;
    }
    let at = r.offset - c.window_at; let row = c.window[at..at + r.length];
    if source::sha256_bytes(row) != r.proof { return false; }
    let valid = index_partition(row, title, revision, lines) { triple => facts.append(triple); facts.push('\n'); };
    if !valid { return false; }
    proof.append(row); return true;
}
fn index_page(build: IndexBuild&, prior: IndexCache&, key: u8[:], title: u8[:], ns: i64, pageid: i64, revision: i64, model: u8[:], content: u8[:]) -> IndexResult {
    if !index_key_valid(key) || (build.key.len > 0 && build.key != key) || !index_identity(title, ns, pageid, revision, model) ||
       !index_unique(build, title, pageid, revision) || content.len > corpus_max_page || !source::valid_utf8(content) { return IndexResult.Invalid; }
    let digest = source::sha256_bytes(content); let lines = 1 + wiki_lines(content);
    var proof = str(""); var facts = profiling::Facts {}; var hit = false; var proof_digest: u8[32] = [0; 32];
    if prior.valid && prior.key == key {
        let old = prior.titles.get(title);
        if old {
            let r = prior.records[old];
            if r.pageid == pageid && r.revision == revision && r.ns == ns && r.bytes == content.len && r.lines == lines &&
               r.content == digest && index_model(prior, r) == model {
                hit = index_reuse(prior, r, title, revision, lines, proof, facts.rows);
                if hit { proof_digest = r.proof; }
            }
        }
    }
    if !hit {
        proof.clear(); facts.rows.clear();
        format(facts.rows, "Page:", title, "\trevision\t=", revision, "\n");
        format(proof, facts.rows[..facts.rows.len - 1], "\t", title, "\t", revision, "\t0\tdirect\n");
        if !extract_wiki_page(facts, proof, title, ns, revision, model, content) { return IndexResult.Invalid; }
        var remaining: const u8[:] = facts.rows; var matched = true;
        let valid = index_partition(proof, title, revision, lines) { triple =>
            let row, tail, found = split_once(remaining, '\n'); remaining = tail;
            if !found || row != triple { matched = false; }
        };
        if !valid || !matched || remaining.len != 0 { return IndexResult.Invalid; }
        proof_digest = source::sha256_bytes(proof);
    }
    if build.evidence.len > index_max - proof.len || build.facts.rows.len > index_max - facts.rows.len { return IndexResult.Invalid; }
    let r = IndexRecord { pageid: pageid, revision: revision, ns: ns as i32, bytes: content.len as i32, lines: lines as i32, offset: build.evidence.len,
          length: proof.len as i32, content: digest, proof: proof_digest };
    build.evidence.append(proof); build.facts.rows.append(facts.rows); index_store(build, r, title, model);
    if build.key.len == 0 { build.key.append(key); }
    return if hit { IndexResult.Hit } else { IndexResult.Extracted };
}
fn index_cache_manifest(build: IndexBuild&, key: u8[:], out: u8[>..]&) -> bool {
    if !index_key_valid(key) || build.key != key || build.records.len == 0 || build.evidence.len <= 0 || build.evidence.len > index_max { return false; }
    let e = build;
    if 24 + key.len + e.records.len * index_record_bytes + e.names.len + 32 > index_max { return false; }
    var raw = str(index_magic); binary::write_u32le(raw, key.len as u32); binary::write_u32le(raw, e.records.len as u32);
    binary::write_i64le(raw, build.evidence.len); raw.append(key);
    for r in e.records {
        binary::write_i64le(raw, r.pageid); binary::write_i64le(raw, r.revision); binary::write_u32le(raw, r.ns as u32);
        binary::write_u32le(raw, r.bytes as u32); binary::write_u32le(raw, r.lines as u32); binary::write_i64le(raw, r.offset);
        binary::write_u32le(raw, r.length as u32); binary::write_u16le(raw, r.title_len as u16); binary::write_u16le(raw, r.model_len as u16);
        raw.append(r.content); raw.append(r.proof); raw.append(index_title(e, r)); raw.append(index_model(e, r));
    }
    raw.append(source::sha256_bytes(raw)); out.append(raw); return true;
}
