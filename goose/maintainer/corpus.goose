// An offline, site-scoped inventory of immutable page revisions. No content
// lives here; each row references a digest of a supplied source batch.
namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;
import .api_title;

const corpus_site = "https://www.poe2wiki.net/api.php";
const corpus_max_batch = 64 * 1024 * 1024;
const corpus_max_page = 4 * 1024 * 1024;
const corpus_max_pages = 2000000;
const corpus_max_batches = 4096;

enum CorpusFormat { Api, JsonLines }
enum CorpusResult { Added, Reused, DuplicateBatch, Overlap, Conflict, Invalid, WrongSite, Limit, Complete, Incomplete }
struct CorpusPage {
    id:       i64, revision: i64, latest: i64, ns: i32,
    title_at: i32 = 0, title_len: i32 = 0, model_at: i32 = 0, model_len: i32 = 0,
    batch:    i32, ordinal: i32, bytes: i32, lines: i32, digest: u8[32],
}
struct CorpusBatch {
    digest: u8[32], bytes: i64, first: i32, count: i32, format: CorpusFormat,
}
struct CorpusCoverage {
    ns:    i32, expected: i64 = 0, matched: i64 = 0, missing: i64 = 0,
    stale: i64                = 0, ahead: i64 = 0, identity_mismatch: i64 = 0, unexpected: i64 = 0, historical: i64 = 0,
}
root struct Corpus {
    pages:         CorpusPage[>..]              = [], batches: CorpusBatch[>..] = [], names: u8[>..] = [],
    ids:           dictionary<i64, i32>         = dictionary<i64, i32> {},
    revisions:     dictionary<i64, i32>         = dictionary<i64, i32> {},
    titles:        dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    coverage:      CorpusCoverage[>..]          = [],
    has_inventory: bool                         = false, inventory_digest: u8[32] = [0; 32],
}

fn corpus_title(c: Corpus&, p: CorpusPage) -> const u8[:] { return c.names[p.title_at..p.title_at + p.title_len]; }
fn corpus_model(c: Corpus&, p: CorpusPage) -> const u8[:] { return c.names[p.model_at..p.model_at + p.model_len]; }
fn corpus_namespace(ns: i64) -> bool {
    return (ns >= 0 && ns <= 15) || ns == 274 || ns == 828 || ns == 829 ||
        (ns >= 10000 && ns <= 10016 && ns % 2 == 0);
}
fn corpus_identity(title: u8[:], ns: i64, id: i64, revision: i64) -> bool {
    return id > 0 && revision > 0 && corpus_namespace(ns) && source::valid_utf8(title) &&
        wiki_api_title(ns, title) && wiki_title(title) == title;
}
fn corpus_model_valid(model: u8[:]) -> bool {
    if model.len == 0 || model.len > 128 || !source::valid_utf8(model) { return false; }
    for ch in model { if ch < 32 || ch == 127 { return false; } }
    return true;
}
fn corpus_batch_at(c: Corpus&, digest: u8[32]) -> i64 {
    for batch, i in c.batches { if batch.digest == digest { return i; } }
    return -1;
}
fn corpus_complete(n: CorpusCoverage) -> bool { return n.expected == n.matched && n.unexpected == 0; }
fn corpus_complete_ns(c: Corpus&, ns: i64) -> bool {
    for row in c.coverage { if row.ns == ns { return corpus_complete(row); } }
    return false;
}

fn corpus_check_page(c: Corpus&, page: CorpusPage, title: u8[:], model: u8[:]) -> CorpusResult {
    let found = c.ids.get(page.id);
    if found {
        let old = c.pages[found];
        if old.revision == page.revision && old.ns == page.ns && old.bytes == page.bytes &&
            old.digest == page.digest && c.corpus_title(old) == title && c.corpus_model(old) == model {
            return CorpusResult.Overlap;
        }
        return CorpusResult.Conflict;
    }
    if c.titles.contains(title) || c.revisions.contains(page.revision) { return CorpusResult.Conflict; }
    return CorpusResult.Added;
}
fn corpus_store(c: Corpus&, var p: CorpusPage, title: u8[:], model: u8[:], batch: i32) {
    p.title_at = c.names.len as i32; p.title_len = title.len as i32; c.names.append(title);
    p.model_at = c.names.len as i32; p.model_len = model.len as i32; c.names.append(model);
    p.batch = batch;
    let id = c.pages.len as i32;
    c.ids.insert(p.id, id); c.revisions.insert(p.revision, id);
    c.titles.insert(c.names[p.title_at..p.title_at + p.title_len], id);
    c.pages.push(p);
}

// Current Python wiki audit exports one Snapshot dataclass per JSON line.
// Accept explicit identity fields only; an archived missing page is not a
// captured revision and cannot be used to assert absence.
fn corpus_json_lines_at<F>(raw: u8[:]) -> bool {
    if raw.len == 0 || !ends_with(raw, "\n") { return false; }
    var tail: const u8[:] = raw;
    while tail.len > 0 {
        let offset = raw.len - tail.len;
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        var nodes: json::Node[>..] = []; var decoded = str("");
        let root, error = json::parse(row, nodes, decoded);
        if !profiling::snapshot_visible(root) { return false; }
        let title, title_ok = json::as_string(json::member(root, "title"));
        let id, id_ok = json::as_i64(json::member(root, "page_id"));
        let ns, ns_ok = json::as_i64(json::member(root, "namespace"));
        let rev, rev_ok = json::as_i64(json::member(root, "revision"));
        let model, model_ok = json::as_string(json::member(root, "model"));
        let content, content_ok = json::as_string(json::member(root, "text"));
        let time, time_ok = json::as_string(json::member(root, "server_time"));
        if !title_ok || !id_ok || !ns_ok || !rev_ok || !model_ok || !content_ok || !time_ok || time.len == 0 {
            return false;
        }
        F(title, ns, id, 0, rev, model, content, offset, row.len + 1);
    }
    return true;
}

// Strict bounded source decoder. JSONL coordinates include the newline;
// API pages have no independently decodable row coordinates. Consumers
// must stage output until true and enforce cross-row uniqueness as needed.
fn corpus_json_lines<F>(raw: u8[:]) -> bool {
    return corpus_json_lines_at(raw) { title, ns, id, latest, revision, model, content, offset, length =>
        F(title, ns, id, latest, revision, model, content);
    };
}
fn corpus_visit<F>(raw: u8[:], format: CorpusFormat) -> bool {
    if format == CorpusFormat.JsonLines { return corpus_json_lines_at(raw, F); }
    return profiling::wiki_snapshot_pages_ids(raw, true) { title, ns, id, latest, revision, model, content =>
        F(title, ns, id, latest, revision, model, content, -1, 0);
    };
}
fn corpus_page_status(title: u8[:], ns: i64, id: i64, latest: i64, revision: i64, model: u8[:], content: u8[:]) -> CorpusResult {
    if content.len > corpus_max_page { return CorpusResult.Limit; }
    return if !corpus_identity(title, ns, id, revision) || !corpus_model_valid(model) || !source::valid_utf8(content) ||
        latest < 0 || (latest > 0 && latest < revision) { CorpusResult.Invalid } else { CorpusResult.Added };
}
fn corpus_pages<F>(raw: u8[:], format: CorpusFormat) -> bool {
    if raw.len == 0 || raw.len > corpus_max_batch || !source::valid_utf8(raw) { return false; }
    var accepted = true; var count = 0;
    fn accept(title: u8[:], ns: i64, id: i64, latest: i64, revision: i64, model: u8[:], content: u8[:], offset: i64, length: i64) {
        if !accepted { return; }
        if count >= corpus_max_pages || corpus_page_status(title, ns, id, latest, revision, model, content) != CorpusResult.Added {
            accepted = false; return;
        }
        count++; F(title, ns, id, latest, revision, model, content, offset, length);
    }
    return corpus_visit(raw, format, accept) && accepted && count > 0;
}

// Add one disjoint immutable source batch. A verified in-memory prior
// Corpus can supply metadata for an identical raw-byte digest; title/revision
// uniqueness still has to be checked against the new corpus. No saved
// manifest is accepted as evidence without verifying its source.
fn corpus_add(c: Corpus&, site: u8[:], raw: u8[:], format: CorpusFormat = CorpusFormat.Api, prior: Corpus? = null) -> CorpusResult {
    if site != corpus_site { return CorpusResult.WrongSite; }
    if raw.len == 0 || raw.len > corpus_max_batch || c.batches.len >= corpus_max_batches { return CorpusResult.Limit; }
    let digest = source::sha256_bytes(raw);
    let repeated = c.corpus_batch_at(digest);
    if repeated >= 0 {
        let b = c.batches[repeated];
        return if b.format == format && b.bytes == raw.len { CorpusResult.DuplicateBatch } else { CorpusResult.Conflict };
    }
    let index = c.batches.len as i32;
    fn commit(other: Corpus&, first: i64, count: i64) {
        let start = c.pages.len as i32;
        for page in other.pages[first..first + count] {
            c.corpus_store(page, other.corpus_title(page), other.corpus_model(page), index);
        }
        c.batches.push(CorpusBatch { digest, raw.len, start, count as i32, format });
        c.coverage.clear(); c.has_inventory = false;
    }
    if prior {
        let found = prior.corpus_batch_at(digest);
        if found >= 0 {
            let b = prior.batches[found];
            if b.bytes != raw.len || b.format != format { return CorpusResult.Conflict; }
            if c.pages.len + b.count > corpus_max_pages { return CorpusResult.Limit; }
            for p in prior.pages[b.first..b.first + b.count] {
                let result = c.corpus_check_page(p, prior.corpus_title(p), prior.corpus_model(p));
                if result != CorpusResult.Added { return result; }
            }
            commit(prior, b.first, b.count);
            return CorpusResult.Reused;
        }
    }
    if !source::valid_utf8(raw) { return CorpusResult.Invalid; }
    // Stage only compact metadata, never page bodies. Invalid or overlapping
    // input leaves the committed corpus, including its coverage, untouched.
    var stage = Corpus {};
    var result = CorpusResult.Added;
    fn record(title: u8[:], ns: i64, id: i64, latest: i64, rev: i64, model: u8[:], content: u8[:], offset: i64, length: i64) {
        if result != CorpusResult.Added { return; }
        if c.pages.len + stage.pages.len >= corpus_max_pages { result = CorpusResult.Limit; return; }
        result = corpus_page_status(title, ns, id, latest, rev, model, content);
        if result != CorpusResult.Added { return; }
        let p = CorpusPage { id: id, revision: rev, latest: latest, ns: ns as i32, batch: 0,
            ordinal: stage.pages.len as i32, bytes: content.len as i32, lines: (1 + wiki_lines(content)) as i32, digest: source::sha256_bytes(content) };
        result = c.corpus_check_page(p, title, model);
        if result != CorpusResult.Added { return; }
        result = stage.corpus_check_page(p, title, model);
        if result == CorpusResult.Added { stage.corpus_store(p, title, model, 0); }
    }
    let valid = corpus_visit(raw, format, record);
    if !valid { return CorpusResult.Invalid; }
    if result != CorpusResult.Added { return result; }
    if stage.pages.len == 0 { return CorpusResult.Invalid; }
    commit(stage, 0, stage.pages.len);
    return CorpusResult.Added;
}

// The caller declares a separately collected consolidated allpages/info listing and
// explicitly declares its complete namespace scopes. A raw continuation
// response or a scope inferred from downloaded pages is never sufficient.
// This checks revision-pin correspondence, not source independence or time.
fn corpus_verify_inventory(c: Corpus&, site: u8[:], raw: u8[:], complete_namespaces: i64[:]) -> CorpusResult {
    if site != corpus_site { return CorpusResult.WrongSite; }
    if raw.len == 0 || raw.len > corpus_max_batch || complete_namespaces.len == 0 || complete_namespaces.len > 64 {
        return CorpusResult.Limit;
    }
    let digest = source::sha256_bytes(raw);
    if c.corpus_batch_at(digest) >= 0 || !source::valid_utf8(raw) { return CorpusResult.Invalid; }
    var scopes: CorpusCoverage[>..] = [];
    var namespace_index = dictionary<i64, i32> {};
    for ns in complete_namespaces {
        if !corpus_namespace(ns) || namespace_index.contains(ns) { return CorpusResult.Invalid; }
        namespace_index.insert(ns, scopes.len as i32); scopes.push(CorpusCoverage { ns: ns as i32 });
    }
    var nodes: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(raw, nodes, decoded);
    let query = json::member(root, "query"); let pages = json::member(query, "pages");
    if !profiling::snapshot_visible(root) || !profiling::snapshot_visible(query) || !profiling::snapshot_array(pages) ||
        json::member(root, "error") || json::member(root, "errors") || json::member(root, "warning") || json::member(root, "warnings") || json::member(root, "continue") { return CorpusResult.Invalid; }
    guard pages else { return CorpusResult.Invalid; }
    var ids = dictionary<i64, bool> {};
    var titles = dictionary<const u8[:], bool> {};
    var revisions = dictionary<i64, bool> {};
    var seen: bool[>..] = []; seen.resize(c.pages.len, false);
    var result = CorpusResult.Complete;
    fn expected(row: json::Node&) {
        if result == CorpusResult.Invalid || result == CorpusResult.Limit { return; }
        if ids.count >= corpus_max_pages { result = CorpusResult.Limit; return; }
        let id, id_ok = json::as_i64(json::member(row, "pageid"));
        let ns, ns_ok = json::as_i64(json::member(row, "ns"));
        let rev, rev_ok = json::as_i64(json::member(row, "lastrevid"));
        let title, title_ok = json::as_string(json::member(row, "title"));
        let scope = namespace_index.get(ns);
        if !profiling::snapshot_visible(row) || !id_ok || !ns_ok || !rev_ok || !title_ok || !scope ||
            json::member(row, "missing") || json::member(row, "invalid") || json::member(row, "revisions") ||
            json::member(row, "slots") || json::member(row, "content") || json::member(row, "*") || !corpus_identity(title, ns, id, rev) ||
            ids.contains(id) || titles.contains(title) || revisions.contains(rev) {
            result = CorpusResult.Invalid; return;
        }
        ids.insert(id, true); titles.insert(title, true); revisions.insert(rev, true);
        let s = &scopes[scope];
        s.expected++;
        let found = c.ids.get(id);
        if found {
            let p = c.pages[found];
            if p.ns != ns || c.corpus_title(p) != title { s.identity_mismatch++; }
            else {
                seen[found] = true;
                if p.revision < rev { s.stale++; }
                else if p.revision > rev { s.ahead++; }
                else { s.matched++; if p.latest > rev { s.historical++; } }
            }
        } else if c.titles.contains(title) { s.identity_mismatch++; }
        else { s.missing++; }
    }
    json::each(pages, expected);
    if result != CorpusResult.Complete { return result; }
    for p, i in c.pages {
        let scope = namespace_index.get(p.ns);
        if scope && !seen[i] { scopes[scope].unexpected++; }
    }
    sort(scopes) { a, b => a.ns < b.ns };
    for s in scopes { if !corpus_complete(s) { result = CorpusResult.Incomplete; } }
    c.coverage.clear(); c.coverage.append(scopes);
    c.inventory_digest = digest; c.has_inventory = true;
    return result;
}

fn corpus_digest_text(out: u8[>..]&, digest: u8[32]) {
    let hex = "0123456789abcdef";
    for b in digest { out.push(hex[b / 16]); out.push(hex[b % 16]); }
}
fn corpus_json_digest(out: u8[>..]&, digest: u8[32]) {
    out.push('"'); corpus_digest_text(out, digest); out.push('"');
}

// Sort the inventory by stable page ID and batches by their raw-byte digest
// so parallel/disjoint collection order does not change the manifest.
fn corpus_manifest(c: Corpus&, out: u8[>..]&) {
    var batches: i32[>..] = [];
    for i in c.batches.len { batches.push(i as i32); }
    fn batch_order(a: i32, b: i32) -> bool {
        let lhs = c.batches[a].digest; let rhs = c.batches[b].digest;
        for i in 32 {
            if lhs[i] != rhs[i] { return lhs[i] < rhs[i]; }
        }
        return false;
    }
    sort(batches, batch_order);
    var rank:  i32[>..] = []; rank.resize(batches.len, 0);
    var pages: i32[>..] = [];
    for i in c.pages.len { pages.push(i as i32); }
    sort(pages) { a, b => c.pages[a].id < c.pages[b].id };
    format(out, "{\"format\":\"maintainer.corpus.v1\",\"site\":");
    json::format_string(out, corpus_site);
    format(out, ",\"site_binding\":\"declared\",\"coverage_basis\":\"", if c.has_inventory { "declared_inventory_checked" } else { "none" }, "\",\"inventory_sha256\":");
    if c.has_inventory { corpus_json_digest(out, c.inventory_digest); } else { out.append("null"); }
    out.append(",\"complete_namespaces\":[");
    var first = true;
    for s in c.coverage {
        if !corpus_complete(s) { continue; }
        if !first { out.push(','); }
        first = false; format(out, s.ns);
    }
    out.append("],\"namespace_coverage\":[");
    for s, i in c.coverage {
        if i > 0 { out.push(','); }
        format(out, "{\"ns\":", s.ns, ",\"complete\":", if corpus_complete(s) { "true" } else { "false" },
            ",\"expected\":", s.expected, ",\"matched\":", s.matched, ",\"missing\":", s.missing,
            ",\"stale\":", s.stale, ",\"ahead\":", s.ahead, ",\"identity_mismatch\":", s.identity_mismatch,
            ",\"unexpected\":", s.unexpected, ",\"historical\":", s.historical, "}");
    }
    out.append("],\"batches\":[");
    for index, i in batches {
        if i > 0 { out.push(','); }
        rank[index] = i as i32;
        let b = c.batches[index];
        format(out, "{\"id\":", i, ",\"sha256\":"); corpus_json_digest(out, b.digest);
        format(out, ",\"bytes\":", b.bytes, ",\"pages\":", b.count, ",\"format\":\"",
            if b.format == CorpusFormat.Api { "mediawiki-api" } else { "python-snapshot-jsonl" }, "\"}");
    }
    out.append("],\"pages\":[");
    for index, i in pages {
        if i > 0 { out.push(','); }
        let p = c.pages[index];
        format(out, "{\"pageid\":", p.id, ",\"ns\":", p.ns, ",\"title\":"); json::format_string(out, c.corpus_title(p));
        format(out, ",\"revision\":", p.revision, ",\"observed_latest\":");
        if p.latest > 0 { format(out, p.latest); } else { out.append("null"); }
        out.append(",\"model\":"); json::format_string(out, c.corpus_model(p));
        format(out, ",\"content_bytes\":", p.bytes, ",\"content_lines\":", p.lines, ",\"content_sha256\":"); corpus_json_digest(out, p.digest);
        format(out, ",\"batch\":", rank[p.batch], ",\"source_ordinal\":", p.ordinal, "}");
    }
    out.append("]}\n");
}

fn corpus_delta_fields(c: Corpus&, found: i32?, out: u8[>..]&) {
    if found {
        let p = c.pages[found];
        format(out, "\t", c.corpus_title(p), "\t", p.ns, "\t", p.revision, "\t", c.corpus_model(p), "\t");
        corpus_digest_text(out, p.digest);
    } else { out.append("\t\t\t\t\t"); }
}

// A complete declared scope permits a set difference, not a directional
// addition/removal: supplied snapshots can even be in reverse time order.
// A missing page in a partial capture or in another scope proves less.
fn corpus_delta(before: Corpus&, after: Corpus&, out: u8[>..]&) {
    out.append("change\tpageid\told_title\told_ns\told_revision\told_model\told_sha256\tnew_title\tnew_ns\tnew_revision\tnew_model\tnew_sha256\n");
    var ids: i64[>..] = [];
    for p in before.pages { ids.push(p.id); }
    for p in after.pages { if !before.ids.contains(p.id) { ids.push(p.id); } }
    sort(ids);
    for id in ids {
        let a = before.ids.get(id); let b = after.ids.get(id);
        var status: const u8[:] = "";
        if a && b {
            let old = before.pages[a]; let now = after.pages[b];
            let moved = old.ns != now.ns || before.corpus_title(old) != after.corpus_title(now);
            let changed = old.digest != now.digest || old.bytes != now.bytes || before.corpus_model(old) != after.corpus_model(now);
            let other = before.revisions.get(now.revision);
            let reverse = after.revisions.get(old.revision);
            if (other && before.pages[other].id != id) || (reverse && after.pages[reverse].id != id) ||
                (old.revision == now.revision && changed) { status = "conflict"; }
            else if now.revision < old.revision { status = "stale"; }
            else if moved { status = if changed { "moved_changed" } else { "moved" }; }
            else if changed { status = "changed"; }
            else if old.revision != now.revision { status = "revision_only"; }
        } else if a {
            let old = before.pages[a];
            let other = after.revisions.get(old.revision);
            status = if other { "conflict" } else if after.corpus_complete_ns(old.ns) { "absent_from_after_scope" } else { "unobserved" };
        } else if b {
            let now = after.pages[b];
            let other = before.revisions.get(now.revision);
            status = if other { "conflict" } else if before.corpus_complete_ns(now.ns) { "absent_from_before_scope" } else { "newly_observed" };
        }
        if status.len == 0 { continue; }
        format(out, status, "\t", id);
        before.corpus_delta_fields(a, out); after.corpus_delta_fields(b, out); out.push('\n');
    }
}
