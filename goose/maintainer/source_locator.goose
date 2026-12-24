namespace maintainer;
import std;
import binary;
import dictionary;
import source;

// Local optimization of previously checked JSONL shards, not a certificate
// of current whole-shard membership or completeness. Recheck exact selected
// original row bytes, metadata and decoded content on every source lookup.
const locator_magic = "PMLOCV1\n";
const locator_max = 256 * 1024 * 1024;
const locator_source_max = 8 * 1024 * 1024 * 1024;
const locator_header = 16;
const locator_shard_size = 40;
const locator_row_size = 104;
struct LocatorShard { path: const u8[:], digest: u8[32], bytes: i64, rows: i64 }
struct LocatorRow {
    title: const u8[:], model: const u8[:], id: i64, revision: i64, ns: i32, shard: i32, offset: i32, length: i32, bytes: i32, digest: u8[32], row_digest: u8[32],
}
root struct SourceLocator {
    shards: LocatorShard[>..]            = [], rows: LocatorRow[>..] = [], strings: u8[>..] = [],
    titles: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    ready:  bool                         = false,
}
fn locator_expected(expected: const u8[:][:], i: i64, digest: u8[32]) -> bool {
    if expected.len == 0 || expected[i].len == 0 { return true; }
    var hex = str(""); corpus_digest_text(hex, digest); return source::valid_sha256(expected[i]) && expected[i] == hex;
}
fn locator_path(path: u8[:]) -> bool {
    if path.len == 0 || path.len > 4096 || !source::valid_utf8(path) { return false; }
    for c in path { if c < 32 || c == 127 { return false; } } return true;
}
fn build_source_locator(paths: const u8[:][:], out: u8[>..]&, expected: const u8[:][:] = []) -> bool {
    if paths.len == 0 || paths.len > corpus_max_batches || (expected.len > 0 && expected.len != paths.len) { return false; }
    var ids = dictionary<i64, bool> {}; var revisions = dictionary<i64, bool> {}; var titles = dictionary<const u8[:], bool> {}; var names = str("");
    var shard_ids = dictionary<u8[32], bool> {}; var source_bytes = 0;
    var header = str(locator_magic); binary::write_u32le(header, paths.len as u32);
    var shards = str(""); var rows = str(""); var count = 0;
    for path, index in paths {
        if !locator_path(path) { return false; }
        var raw = str(""); let n = read_file(path, 0, corpus_max_batch + 1, raw);
        if n <= 0 || n > corpus_max_batch || source_bytes > locator_source_max - n { return false; } source_bytes += n;
        let digest = source::sha256_bytes(raw);
        if !locator_expected(expected, index, digest) || !shard_ids.insert(digest, true) { return false; }
        var accepted = true; var shard_rows = 0; var next_offset = 0;
        let parsed = corpus_pages(raw, CorpusFormat.JsonLines) { title, ns, pageid, latest, revision, model, content, offset, length =>
            if accepted {
                if latest != 0 || pageid <= 0 || offset != next_offset || length <= 0 || offset > n - length || count >= corpus_max_pages ||
                   ids.contains(pageid) || revisions.contains(revision) || titles.contains(title) ||
                   rows.len > locator_max - locator_header - 32 - paths.len * locator_shard_size - locator_row_size - title.len - model.len { accepted = false; }
                else {
                    ids.insert(pageid, true); revisions.insert(revision, true); let at = names.len; names.append(title); titles.insert(names[at..], true);
                    binary::write_i64le(rows, pageid); binary::write_i64le(rows, revision); binary::write_u32le(rows, ns as u32); binary::write_u32le(rows, index as u32);
                    binary::write_u32le(rows, offset as u32); binary::write_u32le(rows, length as u32); binary::write_u32le(rows, content.len as u32);
                    binary::write_u16le(rows, title.len as u16); binary::write_u16le(rows, model.len as u16);
                    rows.append(source::sha256_bytes(content)); rows.append(source::sha256_bytes(raw[offset..offset + length])); rows.append(title); rows.append(model);
                    next_offset += length; shard_rows++; count++;
                }
            }
        };
        if !parsed || !accepted || shard_rows == 0 || next_offset != n { return false; }
        shards.append(digest); binary::write_u32le(shards, n as u32); binary::write_u32le(shards, shard_rows as u32);
    }
    binary::write_u32le(header, count as u32);
    var packed = str(header, shards, rows); if packed.len > locator_max - 32 { return false; }
    packed.append(source::sha256_bytes(packed)); out.append(packed); return true;
}
fn load_source_locator(c: SourceLocator&, raw: u8[:], paths: const u8[:][:], expected: const u8[:][:] = []) -> bool {
    if c.ready || c.rows.len > 0 || c.shards.len > 0 || raw.len < locator_header + locator_shard_size + locator_row_size + 32 || raw.len > locator_max || !starts_with(raw, locator_magic) { return false; }
    let body = raw[..raw.len - 32]; if source::sha256_bytes(body) != raw[body.len..] { return false; }
    let shards: i64 = binary::u32le(body, 8); let count: i64 = binary::u32le(body, 12);
    if shards != paths.len || shards <= 0 || shards > corpus_max_batches || count <= 0 || count > corpus_max_pages || (expected.len > 0 && expected.len != shards) || locator_header + shards * locator_shard_size + count * locator_row_size > body.len { return false; }
    var at = locator_header; var digests = dictionary<u8[32], bool> {}; var source_bytes = 0; var expected_rows = 0;
    for path, i in paths {
        var digest: u8[32] = [0; 32]; digest[..].copy_from(body[at..at + 32]); let bytes: i64 = binary::u32le(body, at + 32); let rows: i64 = binary::u32le(body, at + 36);
        if !locator_path(path) || !digests.insert(digest, true) || !locator_expected(expected, i, digest) || bytes <= 0 || bytes > corpus_max_batch || rows <= 0 || rows > count - expected_rows || source_bytes > locator_source_max - bytes { return false; }
        let start = c.strings.len; c.strings.append(path); c.shards.push(LocatorShard { c.strings[start..], digest, bytes, rows }); source_bytes += bytes; expected_rows += rows; at += locator_shard_size;
    }
    if expected_rows != count { return false; }
    var ids = dictionary<i64, bool> {}; var revisions = dictionary<i64, bool> {}; var shard = 0; var in_shard = 0; var next_offset = 0;
    for i in count {
        if shard >= shards || at > body.len - locator_row_size { return false; }
        let id, a = binary::read_i64le(body, at); let revision, b = binary::read_i64le(body, at + 8);
        let ns:        i64 = binary::u32le(body, at + 16); let index: i64 = binary::u32le(body, at + 20);
        let offset:    i64 = binary::u32le(body, at + 24); let length: i64 = binary::u32le(body, at + 28); let bytes: i64 = binary::u32le(body, at + 32);
        let title_len: i64 = binary::u16le(body, at + 36); let model_len: i64 = binary::u16le(body, at + 38);
        let title_at = at + locator_row_size; let model_at = title_at + title_len; let end = model_at + model_len;
        if !a || !b || index != shard || offset != next_offset || length <= 0 || offset > c.shards[shard].bytes - length || bytes > corpus_max_page || title_len > 512 || model_len > 128 || end > body.len || in_shard >= c.shards[shard].rows { return false; }
        let title = body[title_at..model_at]; let model = body[model_at..end];
        if !corpus_identity(title, ns, id, revision) || !corpus_model_valid(model) || !ids.insert(id, true) || !revisions.insert(revision, true) || c.titles.contains(title) { return false; }
        var digest: u8[32] = [0; 32]; var line_digest: u8[32] = [0; 32]; digest[..].copy_from(body[at + 40..at + 72]); line_digest[..].copy_from(body[at + 72..at + 104]);
        let start = c.strings.len; c.strings.append(title); let middle = c.strings.len; c.strings.append(model);
        c.titles.insert(c.strings[start..middle], i as i32); c.rows.push(LocatorRow { c.strings[start..middle], c.strings[middle..], id, revision, ns as i32, shard as i32, offset as i32, length as i32, bytes as i32, digest, line_digest });
        next_offset += length; in_shard++; at = end;
        if in_shard == c.shards[shard].rows { if next_offset != c.shards[shard].bytes { return false; } shard++; in_shard = 0; next_offset = 0; }
    }
    if at != body.len || shard != shards { return false; } c.ready = true; return true;
}
fn locator_page<F>(c: SourceLocator&, i: i64) -> bool {
    if !c.ready || i < 0 || i >= c.rows.len { return false; }
    let p = c.rows[i]; let shard = c.shards[p.shard]; var raw = str("");
    if read_file(shard.path, p.offset, p.length, raw) != p.length || source::sha256_bytes(raw) != p.row_digest { return false; }
    var count = 0; var valid = true;
    let parsed = corpus_pages(raw, CorpusFormat.JsonLines) { title, ns, pageid, latest, revision, model, content, offset, length =>
        count++; if count != 1 || offset != 0 || length != raw.len || title != p.title || ns != p.ns || pageid != p.id || revision != p.revision || latest != 0 || model != p.model || content.len != p.bytes || source::sha256_bytes(content) != p.digest { valid = false; }
        else { F(title, ns, revision, model, content); }
    };
    return parsed && valid && count == 1;
}
fn prepare_located_context(c: SourceLocator&, hits: PassageHit[>..]&, pages: dictionary<const u8[:], i32>&, passages: Passage[>..]&, bytes: u8[>..]&) -> bool {
    if !c.ready { return false; } var valid = true;
    pages.each() { title, head =>
        let index = c.titles.get(title);
        if valid && index {
            let good = locator_page(c, index) { title, ns, revision, model, content =>
                if !contains(["wikitext", "Scribunto", "css", "javascript"], model) { valid = false; }
                else { context_page(hits, head, ns, revision, model, content, passages, bytes); }
            };
            if !good { valid = false; }
        }
    };
    if !valid { return false; } review_context(hits); return true;
}
fn pack_located_context(retrieval: u8[:], c: SourceLocator&, limit: i64, out: u8[>..]&) -> bool {
    return pack_context_with(retrieval, limit, out) { hits, pages, passages, bytes => prepare_located_context(c, hits, pages, passages, bytes) };
}
fn investigate_located(game: u8[:], wiki: u8[:], evidence: u8[:], c: SourceLocator&, requests: InvestigationQuery[:], row_budget: i64, byte_budget: i64, out: u8[>..]&) -> bool {
    for request in requests { if request.prose_query.len > 0 || request.prose_limit != 0 { return false; } }
    return investigate_with(game, wiki, evidence, [], requests, row_budget, byte_budget, out) { hits, pages, passages, bytes => prepare_located_context(c, hits, pages, passages, bytes) };
}
