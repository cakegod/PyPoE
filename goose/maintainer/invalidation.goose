namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;

// Static source changes and observed parser dependencies are independent
// evidence. An old parse can predate an event; it does not prove a stale
// server cache or the revision of any expanded template.
struct InvalidationChange {
    pageid:      i64, old_revision: i64, new_revision: i64,
    observed_at: const u8[:] = "", source_capture_sha256: const u8[:] = "", source_capture_raw: const u8[:] = "",
}
struct InvalidationCapture { capture: ParseCapture, raw: const u8[:] }
struct InvalidationPath {
    depth: i32 = -1, via: i32 = -1, fact: i32 = -1, seed: i32 = -1, strength: i32 = 2,
}
struct InvalidationReview {
    pageid: i64, old_node: i32 = -1, new_node: i32 = -1, old_observed: i32 = -1, new_observed: i32 = -1,
    depth:  i32                = 2147483647,
}
struct InvalidationObserved { capture: i32, target: i32, seed: i32, timed: bool = false }
root struct InvalidationSide {
    paths:   InvalidationPath[>..] = [], observed: InvalidationObserved[>..] = [],
    unbound: i64                   = 0, excluded: i64 = 0, depth_withheld: i64 = 0,
}
fn invalidation_role(role: u8[:]) -> bool {
    return plan_explicit_wiki(role) || role == "invokes" || role == "loads_module" ||
        role == "requires" || role == "populated_by" || role == "loads_stylesheet" || role == "uses_stylesheet" ||
        role == "loads_script" || role == "uses_script";
}
fn invalidation_event(change: InvalidationChange, after: Corpus&, p: CorpusPage) -> bool {
    if change.observed_at.len == 0 && change.source_capture_sha256.len == 0 && change.source_capture_raw.len == 0 { return true; }
    if !observed_timestamp(change.observed_at) || !observed_digest(change.source_capture_sha256) ||
        change.source_capture_raw.len == 0 || change.source_capture_raw.len > observation_max ||
        !source::valid_utf8(change.source_capture_raw) || source::sha256_hex(change.source_capture_raw) != change.source_capture_sha256 ||
        p.revision <= change.old_revision { return false; }
    var nodes: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(change.source_capture_raw, nodes, decoded);
    let query = json::member(root, "query"); let rows = json::member(query, "recentchanges");
    if !profiling::snapshot_visible(root) || !profiling::snapshot_visible(query) || !profiling::snapshot_array(rows) ||
        json::member(root, "error") || json::member(root, "errors") || json::member(root, "warnings") { return false; }
    guard rows else { return false; }
    var matched = 0; var event_id = 0; var valid = true;
    json::each(rows) { row =>
        if !profiling::snapshot_object(row) { valid = false; }
        if change_number(row, "pageid") == p.id && change_number(row, "revid") == p.revision {
            let old = change_number(row, "old_revid"); let kind = change_text(row, "type");
            if !profiling::snapshot_visible(row) || change_text(row, "title") != after.corpus_title(p) ||
                change_number(row, "ns") != p.ns || change_text(row, "timestamp") != change.observed_at ||
                !((kind == "new" && old == 0 && change.old_revision == 0) ||
                  (kind == "edit" && old > 0 && old >= change.old_revision && old < p.revision)) { valid = false; }
            else { matched++; event_id = change_number(row, "rcid"); }
        }
    };
    var occurrences = 0;
    json::each(rows) { row => if change_number(row, "rcid") == event_id { occurrences++; } };
    return valid && matched == 1 && event_id > 0 && occurrences == 1;
}
fn invalidation_seed_valid(before: Corpus&, after: Corpus&, rows: InvalidationChange[:]) -> bool {
    if rows.len == 0 || rows.len > 10000 { return false; }
    var seen = dictionary<i64, bool> {}; var timed = 0; var bytes = 0;
    for change in rows {
        if change.pageid <= 0 || seen.contains(change.pageid) || change.old_revision < 0 || change.new_revision < 0 ||
            (change.old_revision == 0 && change.new_revision == 0) { return false; }
        seen.insert(change.pageid, true);
        let old = before.ids.get(change.pageid); let now = after.ids.get(change.pageid);
        if (if old { before.pages[old].revision } else { 0 }) != change.old_revision ||
            (if now { after.pages[now].revision } else { 0 }) != change.new_revision { return false; }
        if old && now {
            let a = before.pages[old]; let b = after.pages[now];
            let body_changed = a.digest != b.digest || a.bytes != b.bytes || before.corpus_model(a) != after.corpus_model(b);
            let moved = before.corpus_title(a) != after.corpus_title(b) || a.ns != b.ns;
            if b.revision < a.revision || (!body_changed && !moved) || (a.revision == b.revision && body_changed) { return false; }
        }
        let other = before.revisions.get(change.new_revision);
        let reverse = after.revisions.get(change.old_revision);
        if (other && before.pages[other].id != change.pageid) || (reverse && after.pages[reverse].id != change.pageid) { return false; }
        if change.observed_at.len > 0 || change.source_capture_sha256.len > 0 || change.source_capture_raw.len > 0 {
            timed++; bytes += change.source_capture_raw.len;
            if timed > 256 || bytes > observation_max || !now || !invalidation_event(change, after, after.pages[now]) { return false; }
        }
    }
    return true;
}
fn invalidation_walk(s: profiling::Snapshot&, w: PlanWiki&, c: Corpus&, changes: InvalidationChange[:], side: InvalidationSide&) {
    side.paths.resize(s.names.len, InvalidationPath {});
    var queue: i32[>..] = [];
    for change, i in changes {
        let page = c.ids.get(change.pageid); if !page { continue; }
        let node = s.nodes.get(str("Page:", c.corpus_title(c.pages[page])));
        if node {
            side.paths[node] = InvalidationPath { depth: 0, seed: i as i32 };
            queue.push(node);
        }
    }
    var edge_strength: i32[>..] = []; edge_strength.resize(s.records.len, -1);
    for row, i in s.records {
        let src, role, dst, valid = plan_triple(row);
        if dst[0] == '=' || !invalidation_role(role) { side.excluded++; continue; }
        let fact = w.index.get(row); if !fact { side.unbound++; continue; }
        let origin = if starts_with(src, "Page:") { src[5..] } else if (role == "declared_by" || role == "populated_by") && starts_with(dst, "Page:") { dst[5..] } else { "" };
        let strength = coverage_strength(c, w, fact, origin);
        if strength > 0 { edge_strength[i] = strength; } else { side.unbound++; }
    }
    var cursor = 0;
    while cursor < queue.len {
        let node = queue[cursor]; cursor++;
        let path = side.paths[node];
        s.graph.each(node, true) { e =>
            let strength = edge_strength[e.element];
            if strength > 0 {
                let prior = side.paths[e.src];
                let depth = path.depth + 1; let quality = min(strength, path.strength);
                if prior.depth < 0 {
                    if depth > plan_max_hops { side.depth_withheld++; }
                    else {
                        side.paths[e.src] = InvalidationPath { depth, node, e.element, path.seed, quality };
                        queue.push(e.src);
                    }
                } else if prior.depth == depth && (quality > prior.strength ||
                      (quality == prior.strength && (changes[path.seed].pageid < changes[prior.seed].pageid ||
                         (changes[path.seed].pageid == changes[prior.seed].pageid && compare(s.records[e.element], s.records[prior.fact]) < 0)))) {
                    side.paths[e.src] = InvalidationPath { depth, node, e.element, path.seed, quality };
                }
            }
        };
    }
}
fn invalidation_observe(c: Corpus&, other: Corpus&, s: profiling::Snapshot&, side: InvalidationSide&, changes: InvalidationChange[:],
    captures: InvalidationCapture[:], is_new: bool, candidates: dictionary<i64, InvalidationReview>&, changed: dictionary<i64, bool>&) -> bool {
    for entry, i in captures {
        let cap = entry.capture;
        let found = c.ids.get(cap.pageid); if !found { continue; }
        let page = c.pages[found];
        if page.revision != cap.revid || page.ns != cap.ns || c.corpus_title(page) != cap.title || changed.contains(page.id) { continue; }
        let alternate = other.ids.get(page.id);
        if alternate && other.pages[alternate].revision == page.revision && (other.pages[alternate].digest != page.digest ||
              other.corpus_model(other.pages[alternate]) != c.corpus_model(page)) { continue; }
        var obs = ObservedSet {};
        if !observed_parse(entry.raw, cap, obs) { return false; }
        var best = -1; var depth = 2147483647; var seed = -1; var timed = false;
        for row in obs.rows {
            if row.property != 0 && row.property < 3 { continue; }
            let node = s.nodes.get(row.target);
            if !node { continue; }
            let path = side.paths[node];
            if path.depth < 0 { continue; }
            if path.depth < depth || (path.depth == depth && (seed < 0 || changes[path.seed].pageid < changes[seed].pageid)) {
                best = node; depth = path.depth; seed = path.seed;
                timed = depth == 0 && changes[seed].observed_at.len > 0 && compare(cap.captured_at, changes[seed].observed_at) < 0;
            }
        }
        if best < 0 { continue; }
        let at = side.observed.len as i32;
        side.observed.push(InvalidationObserved { i as i32, best as i32, seed as i32, timed });
        let review: InvalidationReview& = candidates.get_or_insert(page.id, InvalidationReview { pageid: page.id });
        if is_new {
            if review.new_observed < 0 || timed { review.new_observed = at; }
        } else { if review.old_observed < 0 || timed { review.old_observed = at; } }
        review.depth = min(review.depth, (depth + 1) as i32);
    }
    return true;
}
fn invalidation_write_path(out: u8[>..]&, s: profiling::Snapshot&, w: PlanWiki&, side: InvalidationSide&, var node: i32,
    changes: InvalidationChange[:]) {
    let path = side.paths[node];
    format(out, "{\"changed_pageid\":", changes[path.seed].pageid, ",\"hops\":", path.depth, ",\"confidence\":");
    json::format_string(out, if path.strength == 2 { "revision_bound_explicit_claim" } else { "candidate" });
    out.append(",\"witness\":["); var first = true;
    while side.paths[node].via >= 0 {
        let p = side.paths[node]; let row = s.records[p.fact];
        if !first { out.push(','); } first = false;
        out.push('{'); plan_write_triple(out, row);
        let f = w.index.get(row); if f { out.append(",\"wiki_evidence\":"); plan_write_evidence(out, w, f); }
        out.push('}'); node = p.via;
    }
    out.append("]}");
}
fn invalidation_write_observed(out: u8[>..]&, s: profiling::Snapshot&, w: PlanWiki&, side: InvalidationSide&, at: i32,
    captures: InvalidationCapture[:], changes: InvalidationChange[:]) {
    let p = side.observed[at]; let cap = captures[p.capture].capture;
    out.append("{\"target\":"); json::format_string(out, s.names[p.target]);
    format(out, ",\"page_revision\":", cap.revid, ",\"captured_at\":"); json::format_string(out, cap.captured_at);
    out.append(",\"response_sha256\":"); json::format_string(out, cap.sha256);
    out.append(",\"render_status\":"); json::format_string(out, if p.timed { "capture_predates_validated_dependency_source_event" }
        else if changes[p.seed].observed_at.len > 0 && side.paths[p.target].depth == 0 { "capture_at_or_after_event_transcluded_versions_unknown" }
        else { "observed_dependency_capture_time_not_comparable" });
    out.append(",\"lexical_path\":"); invalidation_write_path(out, s, w, side, p.target, changes); out.push('}');
}
fn invalidate_sources(before: Corpus&, after: Corpus&, old_wiki: u8[:], old_evidence: u8[:], new_wiki: u8[:], new_evidence: u8[:],
    changes: InvalidationChange[:], captures: InvalidationCapture[:], limit: i64, out: u8[>..]&) -> bool {
    if limit < 0 || limit > 10000 || captures.len > 256 || !coverage_inputs(old_wiki, old_evidence) ||
        !coverage_inputs(new_wiki, new_evidence) || !invalidation_seed_valid(before, after, changes) { return false; }
    var capture_bytes = 0; var capture_ids = dictionary<const u8[:], bool> {};
    for entry in captures {
        capture_bytes += entry.raw.len;
        if capture_bytes > observation_max || !observed_capture(entry.capture) || source::sha256_hex(entry.raw) != entry.capture.sha256 ||
            capture_ids.contains(entry.capture.sha256) { return false; }
        capture_ids.insert(entry.capture.sha256, true);
        var probe = ObservedSet {}; if !observed_parse(entry.raw, entry.capture, probe) { return false; }
    }
    var ow = PlanWiki {}; var nw = PlanWiki {};
    if !plan_load_wiki(ow, old_wiki, old_evidence) || !plan_load_wiki(nw, new_wiki, new_evidence) { return false; }
    var og = profiling::Graph {}; var ng = profiling::Graph {};
    var os = profiling::Snapshot { og }; var ns = profiling::Snapshot { ng };
    var old_roots = str(""); var new_roots = str("");
    for ch in changes {
        let p = before.ids.get(ch.pageid); if p { format(old_roots, "Page:", before.corpus_title(before.pages[p]), "\trevision\t=", before.pages[p].revision, "\n"); }
        let q = after.ids.get(ch.pageid); if q { format(new_roots, "Page:", after.corpus_title(after.pages[q]), "\trevision\t=", after.pages[q].revision, "\n"); }
    }
    let old_ok = os.load_facts(old_wiki, old_roots); let new_ok = ns.load_facts(new_wiki, new_roots);
    if (!old_ok && old_wiki.len + old_roots.len > 0) || (!new_ok && new_wiki.len + new_roots.len > 0) { return false; }
    var a = InvalidationSide {}; var b = InvalidationSide {};
    invalidation_walk(os, ow, before, changes, a); invalidation_walk(ns, nw, after, changes, b);
    var changed = dictionary<i64, bool> {}; for row in changes { changed.insert(row.pageid, true); }
    var index = dictionary<i64, InvalidationReview> {};
    fn collect(c: Corpus&, s: profiling::Snapshot&, side: InvalidationSide&, is_new: bool) {
        for p in c.pages {
            if changed.contains(p.id) { continue; }
            let node = s.nodes.get(str("Page:", c.corpus_title(p))); if !node { continue; }
            let path = side.paths[node]; if path.depth < 0 { continue; }
            let row: InvalidationReview& = index.get_or_insert(p.id, InvalidationReview { pageid: p.id });
            if is_new { row.new_node = node; } else { row.old_node = node; }
            row.depth = min(path.depth, row.depth);
        }
    }
    collect(before, os, a, false); collect(after, ns, b, true);
    if !invalidation_observe(before, after, os, a, changes, captures, false, index, changed) ||
       !invalidation_observe(after, before, ns, b, changes, captures, true, index, changed) { return false; }
    var rows: InvalidationReview[>..] = []; index.each() { id, row => rows.push(row); };
    sort(rows) { x, y => if x.depth != y.depth { x.depth < y.depth } else { x.pageid < y.pageid } };
    var stage = str("{\"schema\":\"maintainer.invalidation.v1\",\"policy\":\"review_only\",\"render_status\":\"not_evaluated_live_cache\",\"changed_sources\":[");
    for ch, i in changes {
        if i > 0 { stage.push(','); }
        format(stage, "{\"pageid\":", ch.pageid, ",\"old_revision\":", ch.old_revision, ",\"new_revision\":", ch.new_revision,
            ",\"observed_at\":"); json::format_string(stage, ch.observed_at);
        let p = after.ids.get(ch.pageid); let old = before.ids.get(ch.pageid);
        if (p && after.pages[p].ns == 8) || (old && before.pages[old].ns == 8) {
            stage.append(",\"advisory\":\"site_asset_scope_may_be_broad\"");
        }
        stage.push('}');
    }
    let emit = min(limit, rows.len);
    format(stage, "],\"counts\":{\"total\":", rows.len, ",\"emitted\":", emit, ",\"withheld\":", rows.len - emit,
        ",\"excluded_edges\":", a.excluded + b.excluded, ",\"unbound_edges\":", a.unbound + b.unbound,
        ",\"depth_frontier_edges\":", a.depth_withheld + b.depth_withheld, "},\"reviews\":[");
    for row, i in rows[..emit] {
        if i > 0 { stage.push(','); }
        format(stage, "{\"pageid\":", row.pageid, ",\"title\":");
        let p = after.ids.get(row.pageid); let old = before.ids.get(row.pageid);
        json::format_string(stage, if p { after.corpus_title(after.pages[p]) } else if old { before.corpus_title(before.pages[old]) } else { "" });
        stage.append(",\"source_state\":");
        json::format_string(stage, if p && old { if before.pages[old].digest == after.pages[p].digest { "source_content_unchanged" } else { "source_content_changed" } } else { "unobserved_on_one_side" });
        stage.append(",\"old_static\":"); if row.old_node >= 0 { invalidation_write_path(stage, os, ow, a, row.old_node, changes); } else { stage.append("null"); }
        stage.append(",\"new_static\":"); if row.new_node >= 0 { invalidation_write_path(stage, ns, nw, b, row.new_node, changes); } else { stage.append("null"); }
        stage.append(",\"old_observed\":"); if row.old_observed >= 0 { invalidation_write_observed(stage, os, ow, a, row.old_observed, captures, changes); } else { stage.append("null"); }
        stage.append(",\"new_observed\":"); if row.new_observed >= 0 { invalidation_write_observed(stage, ns, nw, b, row.new_observed, captures, changes); } else { stage.append("null"); }
        stage.append(",\"disposition\":\"review_only\"}");
        if stage.len > 16 * 1024 * 1024 { return false; }
    }
    stage.append("]}\n"); if stage.len > 16 * 1024 * 1024 { return false; } out.append(stage); return true;
}
