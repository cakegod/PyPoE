namespace maintainer;
import std;
import json;
import binary;
import dictionary;
import source;
import profiling;

// Active selection over immutable raw artifacts. The embedded Corpus is an
// identity index only; its batches and completeness scopes stay empty.
const generation_magic = "PMGENV1\n";
const generation_max = 256 * 1024 * 1024;
const generation_source_max = 8 * 1024 * 1024 * 1024;
const generation_header = 80;
const generation_source_size = 44;
const generation_page_size = 88;
const generation_zero: u8[32] = [0; 32];
struct GenerationRange { offset: i32 = -1, length: i32 = 0 }
struct GenerationSource {
    digest:   u8[32], bytes: i64, rows: i32, format: CorpusFormat,
    selected: i32 = 0, verified: bool = false,
}
root struct ActiveGeneration {
    active:       Corpus&, sources: GenerationSource[>..] = [], ranges: GenerationRange[>..] = [],
    source_ids:   dictionary<u8[32], i32>                 = dictionary<u8[32], i32> {},
    slots:        dictionary<i64, i32>                    = dictionary<i64, i32> {},
    fresh_times:  dictionary<i64, u8[20]>                 = dictionary<i64, u8[20]> {},
    parent:       u8[32]                                  = [0; 32], plan: u8[32] = [0; 32],
    source_bytes: i64                                     = 0, manifest_bytes: i64 = generation_header + 32,
    loaded:       bool                                    = false, ready: bool = false, failed: bool = false,
}
fn generation_empty(g: ActiveGeneration&) -> bool {
    return !g.ready && !g.loaded && !g.failed && g.active.pages.len == 0 && g.sources.len == 0 &&
        g.active.batches.len == 0 && !g.active.has_inventory && g.active.coverage.len == 0;
}
fn generation_slot(batch: i64, ordinal: i64) -> i64 { return batch * corpus_max_pages + ordinal; }
fn generation_pin(raw: u8[:], sha: u8[:]) -> u8[32], bool {
    if !source::valid_sha256(sha) { return generation_zero, false; }
    let digest = source::sha256_bytes(raw); var actual = str(""); corpus_digest_text(actual, digest);
    return digest, actual == sha;
}
fn generation_add_artifact(g: ActiveGeneration&, var a: GenerationSource) -> bool {
    if g.sources.len >= corpus_max_batches || a.bytes <= 0 || a.bytes > corpus_max_batch || a.rows <= 0 || a.rows > corpus_max_pages ||
       g.source_bytes > generation_source_max - a.bytes || g.manifest_bytes > generation_max - generation_source_size ||
       g.source_ids.contains(a.digest) { return false; }
    a.selected = 0; g.source_ids.insert(a.digest, g.sources.len as i32); g.sources.push(a);
    g.source_bytes += a.bytes; g.manifest_bytes += generation_source_size; return true;
}
fn generation_range_ok(a: GenerationSource, r: GenerationRange) -> bool {
    return if a.format == CorpusFormat.Api { r.offset == -1 && r.length == 0 }
        else { r.offset >= 0 && r.length > 0 && r.offset <= a.bytes - r.length };
}
fn generation_store(g: ActiveGeneration&, p: CorpusPage, title: u8[:], model: u8[:], batch: i32, r: GenerationRange) -> bool {
    if batch < 0 || batch >= g.sources.len || p.ordinal < 0 || p.ordinal >= g.sources[batch].rows ||
       p.bytes < 0 || p.bytes > corpus_max_page || p.lines < 1 || p.lines > p.bytes + 1 || p.latest < 0 || (p.latest > 0 && p.latest < p.revision) ||
       !corpus_identity(title, p.ns, p.id, p.revision) || !corpus_model_valid(model) || !generation_range_ok(g.sources[batch], r) ||
       g.active.pages.len >= corpus_max_pages || g.manifest_bytes > generation_max - generation_page_size - title.len - model.len ||
       g.active.ids.contains(p.id) || g.active.titles.contains(title) || g.active.revisions.contains(p.revision) ||
       g.slots.contains(generation_slot(batch, p.ordinal)) { return false; }
    g.slots.insert(generation_slot(batch, p.ordinal), g.active.pages.len as i32);
    g.active.corpus_store(p, title, model, batch); g.ranges.push(r); g.sources[batch].selected++;
    g.manifest_bytes += generation_page_size + title.len + model.len; return true;
}
// All rows of a new source are selected; stage compact metadata atomically.
fn generation_add_source(g: ActiveGeneration&, raw: u8[:], format: CorpusFormat, sha256: u8[:]) -> bool {
    if g.ready || g.loaded || g.failed || raw.len == 0 || raw.len > corpus_max_batch || g.sources.len >= corpus_max_batches ||
       g.source_bytes > generation_source_max - raw.len { return false; }
    let digest, pinned = generation_pin(raw, sha256);
    if !pinned || g.source_ids.contains(digest) { return false; }
    var stage = Corpus {}; var ranges: GenerationRange[>..] = [];
    var accepted = true; var bytes = g.manifest_bytes + generation_source_size;
    let parsed = corpus_pages(raw, format) { title, ns, id, latest, revision, model, content, offset, length =>
        if accepted {
            bytes += generation_page_size + title.len + model.len;
            if id <= 0 || bytes > generation_max || g.active.pages.len + stage.pages.len >= corpus_max_pages ||
               stage.ids.contains(id) || stage.titles.contains(title) || stage.revisions.contains(revision) ||
               g.active.ids.contains(id) || g.active.titles.contains(title) || g.active.revisions.contains(revision) { accepted = false; }
            else {
                let p = CorpusPage { id: id, revision: revision, latest: latest, ns: ns as i32, batch: 0, ordinal: stage.pages.len as i32,
                      bytes: content.len as i32, lines: (1 + wiki_lines(content)) as i32, digest: source::sha256_bytes(content) };
                stage.corpus_store(p, title, model, 0); ranges.push(GenerationRange { offset as i32, length as i32 });
            }
        }
    };
    if !parsed || !accepted || stage.pages.len == 0 { return false; }
    let batch = g.sources.len as i32;
    if !generation_add_artifact(g, GenerationSource { digest: digest, bytes: raw.len, rows: stage.pages.len as i32, format: format, verified: true }) { return false; }
    for p, i in stage.pages {
        if !generation_store(g, p, stage.corpus_title(p), stage.corpus_model(p), batch, ranges[i]) { abort("validated generation row"); }
    }
    return true;
}
fn generation_seal(g: ActiveGeneration&) -> bool {
    if g.failed || g.active.pages.len == 0 || g.active.pages.len != g.ranges.len || g.sources.len == 0 ||
       (g.fresh_times.count != 0 && g.fresh_times.count != g.active.pages.len) || g.active.batches.len != 0 ||
       g.active.has_inventory || g.active.coverage.len != 0 || (g.parent == generation_zero) != (g.plan == generation_zero) { return false; }
    for a in g.sources { if !a.verified || a.selected <= 0 || (g.parent == generation_zero && a.selected != a.rows) { return false; } }
    g.ready = true; return true;
}
// Only the ready-only public encoder exports a sealed manifest. The same
// canonical bytes bind a staged coverage report before source replay.
fn generation_manifest(g: ActiveGeneration&, out: u8[>..]&) -> bool {
    return g.ready && generation_manifest_bytes(g, out);
}
fn generation_manifest_bytes(g: ActiveGeneration&, out: u8[>..]&) -> bool {
    if (!g.ready && !g.loaded) || g.failed || g.manifest_bytes > generation_max { return false; }
    var raw = str(generation_magic); raw.append(g.parent); raw.append(g.plan);
    binary::write_u32le(raw, g.sources.len as u32); binary::write_u32le(raw, g.active.pages.len as u32);
    for a in g.sources {
        raw.append(a.digest); binary::write_u32le(raw, a.bytes as u32); binary::write_u32le(raw, a.rows as u32);
        binary::write_u32le(raw, if a.format == CorpusFormat.Api { 0 } else { 1 });
    }
    for p, i in g.active.pages {
        let r = g.ranges[i]; let title = g.active.corpus_title(p); let model = g.active.corpus_model(p);
        binary::write_i64le(raw, p.id); binary::write_i64le(raw, p.revision); binary::write_i64le(raw, p.latest);
        binary::write_u32le(raw, p.ns as u32); binary::write_u32le(raw, p.batch as u32); binary::write_u32le(raw, p.ordinal as u32);
        binary::write_u32le(raw, p.bytes as u32); binary::write_u32le(raw, p.lines as u32);
        binary::write_u32le(raw, (r.offset + 1) as u32); binary::write_u32le(raw, r.length as u32);
        binary::write_u16le(raw, title.len as u16); binary::write_u16le(raw, model.len as u16);
        raw.append(p.digest); raw.append(title); raw.append(model);
    }
    if raw.len + 32 != g.manifest_bytes { return false; }
    raw.append(source::sha256_bytes(raw)); out.append(raw); return true;
}
fn generation_load_manifest(g: ActiveGeneration&, raw: u8[:]) -> bool {
    if !generation_empty(g) || raw.len < generation_header + generation_source_size + generation_page_size + 32 ||
       raw.len > generation_max || !starts_with(raw, generation_magic) { return false; }
    let body = raw[..raw.len - 32];
    if source::sha256_bytes(body) != raw[body.len..] { return false; }
    g.failed = true;
    g.parent[..].copy_from(raw[8..40]); g.plan[..].copy_from(raw[40..72]);
    if (g.parent == generation_zero) != (g.plan == generation_zero) { return false; }
    let source_count: i64 = binary::u32le(raw, 72); let pages: i64 = binary::u32le(raw, 76);
    if source_count <= 0 || source_count > corpus_max_batches || pages <= 0 || pages > corpus_max_pages ||
       generation_header + source_count * generation_source_size + pages * generation_page_size > body.len { return false; }
    var at = generation_header;
    for i in source_count {
        var digest: u8[32] = [0; 32]; digest[..].copy_from(body[at..at + 32]);
        let bytes: i64 = binary::u32le(body, at + 32); let rows: i64 = binary::u32le(body, at + 36); let kind = binary::u32le(body, at + 40);
        if kind > 1 || rows > corpus_max_pages || !generation_add_artifact(g, GenerationSource { digest, bytes, rows as i32,
                 if kind == 0 { CorpusFormat.Api } else { CorpusFormat.JsonLines } }) { return false; }
        at += generation_source_size;
    }
    for i in pages {
        if at > body.len - generation_page_size { return false; }
        let id, a = binary::read_i64le(body, at); let revision, b = binary::read_i64le(body, at + 8); let latest, c = binary::read_i64le(body, at + 16);
        let ns:        i64 = binary::u32le(body, at + 24); let batch: i64 = binary::u32le(body, at + 28); let ordinal: i64 = binary::u32le(body, at + 32);
        let bytes:     i64 = binary::u32le(body, at + 36); let lines: i64 = binary::u32le(body, at + 40);
        let offset:    i64 = binary::u32le(body, at + 44); let length: i64 = binary::u32le(body, at + 48);
        let title_len: i64 = binary::u16le(body, at + 52); let model_len: i64 = binary::u16le(body, at + 54);
        let title_at = at + generation_page_size; let model_at = title_at + title_len; let end = model_at + model_len;
        if !a || !b || !c || !corpus_namespace(ns) || batch >= g.sources.len || ordinal >= corpus_max_pages ||
           bytes > corpus_max_page || lines > bytes + 1 || offset > corpus_max_batch + 1 || length > corpus_max_batch ||
           title_len > 512 || model_len > 128 || end > body.len { return false; }
        var digest: u8[32] = [0; 32]; digest[..].copy_from(body[at + 56..at + 88]);
        let p = CorpusPage { id: id, revision: revision, latest: latest, ns: ns as i32, batch: batch as i32, ordinal: ordinal as i32,
              bytes: bytes as i32, lines: lines as i32, digest: digest };
        if !generation_store(g, p, body[title_at..model_at], body[model_at..end], batch as i32, GenerationRange { (offset - 1) as i32, length as i32 }) { return false; }
        at = end;
    }
    if at != body.len || g.manifest_bytes != raw.len { return false; }
    for a in g.sources { if a.selected == 0 || (g.parent == generation_zero && a.selected != a.rows) { return false; } }
    g.failed = false; g.loaded = true; return true;
}
// Revalidate every row of the exact pinned artifact, including inactive
// rows. Consumer callbacks stage results until the whole artifact passes.
fn generation_replay_source<F>(g: ActiveGeneration&, raw: u8[:], format: CorpusFormat, sha256: u8[:]) -> i64 {
    if raw.len == 0 || raw.len > corpus_max_batch { return -1; }
    let digest, pinned = generation_pin(raw, sha256); if !pinned { return -1; }
    let found = g.source_ids.get(digest); guard found else { return -1; }
    let a = g.sources[found]; if a.bytes != raw.len || a.format != format { return -1; }
    var ids = dictionary<i64, bool> {}; var revisions = dictionary<i64, bool> {}; var titles = dictionary<const u8[:], bool> {};
    var names = str(""); var ordinal = 0; var matched = 0; var accepted = true;
    let parsed = corpus_pages(raw, format) { title, ns, id, latest, revision, model, content, offset, length =>
        if accepted {
            if id <= 0 || ordinal >= a.rows || ids.contains(id) || revisions.contains(revision) || titles.contains(title) { accepted = false; }
            else {
                ids.insert(id, true); revisions.insert(revision, true); let at = names.len; names.append(title); titles.insert(names[at..], true);
                let selected = g.slots.get(generation_slot(found, ordinal));
                if selected {
                    let p = g.active.pages[selected]; let r = g.ranges[selected];
                    if p.id != id || p.ns != ns || p.revision != revision || p.latest != latest || p.bytes != content.len ||
                       p.lines != 1 + wiki_lines(content) || p.digest != source::sha256_bytes(content) || g.active.corpus_title(p) != title ||
                       g.active.corpus_model(p) != model || r.offset != offset || r.length != length { accepted = false; }
                    else { matched++; F(selected, title, ns, id, latest, revision, model, content, offset, length); }
                }
                ordinal++;
            }
        }
    };
    return if parsed && accepted && ordinal == a.rows && matched == a.selected { found } else { -1 };
}
fn generation_verify_source(g: ActiveGeneration&, raw: u8[:], format: CorpusFormat, sha256: u8[:]) -> bool {
    if !g.loaded || g.ready || g.failed { return false; }
    let i = generation_replay_source(g, raw, format, sha256) { index, title, ns, id, latest, rev, model, content, offset, length => };
    if i < 0 { return false; }
    g.sources[i].verified = true; return true;
}
fn generation_source_pages<F>(g: ActiveGeneration&, raw: u8[:], format: CorpusFormat, sha256: u8[:]) -> bool {
    return g.ready && !g.failed && generation_replay_source(g, raw, format, sha256, F) >= 0;
}

fn generation_text(row: json::Node?, key: u8[:]) -> const u8[:] {
    let v, ok = json::as_string(json::member(row, key)); return if ok { v } else { "" };
}
fn generation_int(row: json::Node?, key: u8[:]) -> i64 {
    let v, ok = json::as_i64(json::member(row, key)); return if ok { v } else { -1 };
}
fn generation_bool(row: json::Node?, key: u8[:], value: bool) -> bool {
    let v, ok = json::as_bool(json::member(row, key)); return ok && v == value;
}
fn generation_null(row: json::Node?, key: u8[:]) -> bool {
    let n = json::member(row, key); guard n else { return false; }
    return match n.val { Null => true, _ => false };
}
// Refreshes are explicit current API revision captures; historical JSONL and
// ordinary base captures never prove a current refresh timestamp.
fn generation_capture_times(raw: u8[:], times: dictionary<i64, u8[20]>&) -> bool {
    if raw.len == 0 || raw.len > corpus_max_batch || !source::valid_utf8(raw) { return false; }
    var nodes: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(raw, nodes, decoded); let query = json::member(root, "query"); let pages = json::member(query, "pages");
    if !profiling::snapshot_visible(root) || !profiling::snapshot_visible(query) || !profiling::snapshot_array(pages) ||
       !generation_bool(root, "batchcomplete", true) || json::member(root, "error") || json::member(root, "errors") ||
       json::member(root, "warning") || json::member(root, "warnings") || json::member(root, "continue") { return false; }
    for key in ["normalized", "redirects", "converted", "interwiki"] { if json::member(query, key) || json::member(root, key) { return false; } }
    var server: u8[20] = [0; 20];
    let when_now = generation_text(root, "curtimestamp"); if !observed_timestamp(when_now) { return false; }
    server[..].copy_from(when_now);
    guard pages else { return false; }
    var valid = true;
    json::each(pages) { page =>
        let id = generation_int(page, "pageid"); let latest = generation_int(page, "lastrevid"); let revisions = json::member(page, "revisions");
        if !revisions || !profiling::snapshot_visible(page) || !profiling::snapshot_array(revisions) || id <= 0 || times.contains(id) { valid = false; }
        else {
            let rev = revisions.first; let revision = generation_int(rev, "revid"); let when = generation_text(rev, "timestamp");
            if !rev || rev.next || !profiling::snapshot_visible(rev) || revision <= 0 || revision != latest ||
               !observed_timestamp(when) || compare(when, server[..]) > 0 { valid = false; }
            else { var stamp: u8[20] = [0; 20]; stamp[..].copy_from(when); times.insert(id, stamp); }
        }
    };
    return valid && times.count > 0;
}
fn generation_add_changed_source(g: ActiveGeneration&, raw: u8[:], format: CorpusFormat, sha256: u8[:]) -> bool {
    if format != CorpusFormat.Api || g.active.pages.len != g.fresh_times.count { return false; }
    var times = dictionary<i64, u8[20]> {};
    if !generation_capture_times(raw, times) { return false; }
    let before = g.active.pages.len;
    if !generation_add_source(g, raw, format, sha256) { return false; }
    if g.active.pages.len - before != times.count { g.failed = true; return false; }
    times.each() { id, time => g.fresh_times.insert(id, time); };
    return true;
}

// A supplied discovery plan is only a declaration. Every transition binds
// explicit prior identity/content and independent pinned current capture.
fn generation_plan(prior: ActiveGeneration&, captured: ActiveGeneration&, raw: u8[:], selected: dictionary<i64, i32>&) -> bool {
    if raw.len == 0 || raw.len > generation_max || !source::valid_utf8(raw) { return false; }
    var nodes: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(raw, nodes, decoded);
    if !profiling::snapshot_visible(root) || generation_text(root, "format") != "maintainer.refresh_discovery.v1" ||
       generation_text(root, "site") != corpus_site || generation_text(root, "site_binding") != "declared" ||
       generation_text(root, "retention_continuity") != "not_established" || !generation_bool(root, "complete_namespace_claim", false) ||
       !generation_bool(root, "publish_authorized", false) || !generation_bool(root, "window_gap", false) || !generation_bool(root, "older_window", false) { return false; }
    let start = generation_text(root, "window_start"); let end = generation_text(root, "window_end");
    let cursor = json::member(root, "prior_cursor"); let next_cursor = json::member(root, "next_cursor");
    let through = generation_text(cursor, "through"); let next_through = generation_text(next_cursor, "through");
    let cursor_id = generation_int(cursor, "rcid"); let next_id = generation_int(next_cursor, "rcid");
    if !observed_timestamp(start) || !observed_timestamp(end) || compare(start, end) > 0 || !profiling::snapshot_object(cursor) ||
       !profiling::snapshot_object(next_cursor) || !observed_timestamp(through) || compare(start, through) > 0 || compare(through, end) > 0 ||
       next_through != end || cursor_id < 0 || next_id < cursor_id { return false; }
    let pins = json::member(root, "capture_sha256"); let coverage = json::member(root, "coverage"); let tasks = json::member(root, "tasks");
    if !profiling::snapshot_array(pins) || !profiling::snapshot_object(coverage) || !profiling::snapshot_array(tasks) ||
       !generation_bool(coverage, "terminal_response", true) || generation_int(coverage, "omitted_tasks") != 0 { return false; }
    guard pins && tasks else { return false; }
    var digests = dictionary<const u8[:], bool> {}; var valid = true;
    json::each(pins) { node =>
        let v, ok = json::as_string(node); if !ok || !source::valid_sha256(v) || digests.contains(v) || digests.count >= corpus_max_batches { valid = false; }
        else { digests.insert(v, true); }
    };
    if !valid || digests.count == 0 { return false; }
    var ids = dictionary<i64, bool> {}; var count = 0;
    json::each(tasks) { row =>
        if valid {
            let id = generation_int(row, "pageid"); let highest = generation_int(row, "highest_observed_revision");
            let title = generation_text(row, "last_observed_title"); let ns = generation_int(row, "last_observed_namespace");
            let first = generation_text(row, "first_observed_timestamp"); let last = generation_text(row, "last_observed_timestamp");
            let when = generation_text(row, "highest_revision_timestamp"); let low_id = generation_int(row, "first_rcid"); let high_id = generation_int(row, "last_rcid");
            let status = generation_text(row, "status"); let kinds = json::member(row, "event_kinds");
            if count >= 100000 || !profiling::snapshot_visible(row) || id <= 0 || highest <= 0 || ids.contains(id) ||
               !corpus_identity(title, ns, id, highest) || !generation_bool(row, "review_only", true) || !generation_null(row, "last_observed_move_target") ||
               !generation_null(row, "move_target_namespace") || !kinds || !profiling::snapshot_array(kinds) ||
               !observed_timestamp(first) || !observed_timestamp(last) || !observed_timestamp(when) ||
               compare(first, start) < 0 || compare(last, end) > 0 || compare(first, when) > 0 || compare(when, last) > 0 || low_id <= 0 || high_id < low_id || high_id > next_id { valid = false; }
            var edit = false; var new_page = false;
            if valid && kinds { json::each(kinds) { kind =>
                let k, ok = json::as_string(kind);
                if ok && k == "edit" && !edit { edit = true; }
                else if ok && k == "new" && !new_page { new_page = true; }
                else { valid = false; }
            }; }
            if valid && !edit && !new_page { valid = false; }
            if valid {
                count++; ids.insert(id, true);
                let old = prior.active.ids.get(id); let fresh = captured.active.ids.get(id);
                var old_revision = 0; var old_latest = 0;
                if old {
                    let p = prior.active.pages[old]; old_revision = p.revision; old_latest = p.latest;
                    var sha = str(""); corpus_digest_text(sha, p.digest);
                    if generation_int(row, "prior_pageid") != id || generation_int(row, "prior_revision") != p.revision ||
                       generation_int(row, "prior_namespace") != p.ns || generation_text(row, "prior_title") != prior.active.corpus_title(p) ||
                       generation_text(row, "prior_content_sha256") != sha || title != prior.active.corpus_title(p) || ns != p.ns { valid = false; }
                } else {
                    for key in ["prior_pageid", "prior_revision", "prior_namespace", "prior_title", "prior_content_sha256"] {
                        if !generation_null(row, key) { valid = false; }
                    }
                }
                // Revision IDs have global page ownership. Check against
                // all prior selected rows before any are replaced.
                let owner = prior.active.revisions.get(highest);
                if owner && prior.active.pages[owner].id != id { valid = false; }
                if valid && status == "refresh_revision" {
                    if !fresh || !generation_bool(row, "generation_eligible", true) || !generation_bool(row, "generation_chain_ok", true) ||
                       highest <= old_revision || highest < old_latest || (!old && !new_page) { valid = false; }
                    else {
                        let p = captured.active.pages[fresh]; let time = captured.fresh_times.get(id);
                        if !time || time[..] != when || p.revision != highest || p.latest != highest || p.ns != ns || captured.active.corpus_title(p) != title { valid = false; }
                        else { selected.insert(id, fresh); }
                    }
                } else if valid && status == "observed_revision_already_captured_or_newer" {
                    if !old || fresh || highest > old_revision || !generation_bool(row, "generation_eligible", false) || !generation_bool(row, "generation_chain_ok", true) { valid = false; }
                } else { valid = false; }
            }
        }
    };
    return valid && count == generation_int(coverage, "included_tasks") && selected.count == captured.active.pages.len && selected.count > 0;
}
fn generation_copy_page(next: ActiveGeneration&, src: ActiveGeneration&, i: i64) -> bool {
    let p = src.active.pages[i]; let a = src.sources[p.batch]; let batch = next.source_ids.get(a.digest);
    return batch && generation_store(next, p, src.active.corpus_title(p), src.active.corpus_model(p), batch, src.ranges[i]);
}
fn generation_apply(prior: ActiveGeneration&, captured: ActiveGeneration&, plan_raw: u8[:], plan_sha256: u8[:], next: ActiveGeneration&) -> bool {
    if !prior.ready || prior.failed || !captured.ready || captured.failed || captured.fresh_times.count != captured.active.pages.len ||
       !generation_empty(next) { return false; }
    let plan, pinned = generation_pin(plan_raw, plan_sha256); if !pinned { return false; }
    var selected = dictionary<i64, i32> {};
    if !generation_plan(prior, captured, plan_raw, selected) { return false; }
    var parent = str(""); if !generation_manifest(prior, parent) { return false; }
    next.failed = true; next.parent = source::sha256_bytes(parent); next.plan = plan;
    // Preserve retained source order; a source with no active rows is omitted.
    var keep: bool[>..] = []; keep.resize(prior.sources.len, false);
    for p in prior.active.pages { if !selected.contains(p.id) { keep[p.batch] = true; } }
    for a, i in prior.sources { if keep[i] && !generation_add_artifact(next, a) { return false; } }
    for a in captured.sources { if !generation_add_artifact(next, a) { return false; } }
    // Existing page order remains stable; new IDs follow captured order.
    for p, i in prior.active.pages {
        let fresh = selected.get(p.id);
        if !(if fresh { generation_copy_page(next, captured, fresh) } else { generation_copy_page(next, prior, i) }) { return false; }
    }
    for p, i in captured.active.pages { if !prior.active.ids.contains(p.id) && !generation_copy_page(next, captured, i) { return false; } }
    next.failed = false;
    if !generation_seal(next) { next.failed = true; return false; }
    return true;
}
