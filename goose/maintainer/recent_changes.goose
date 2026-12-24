namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;

// RecentChanges discovery only; a cursor is a checked request boundary,
// never a claim about retention, deletion, or rendered page freshness.
struct ChangeCursor { through: const u8[:], rcid: i64 }
struct ChangeWindow { site: const u8[:], start: const u8[:], end: const u8[:], prior: ChangeCursor }
struct ChangeBatch { raw: const u8[:], request_continue: const u8[:] = "", request_rccontinue: const u8[:] = "" }
struct ChangeTask {
    pageid:        i64, prior: i32 = -1, title_at: i32 = 0, title_len: i32 = 0, ns: i64 = -1,
    highest:       i64             = 0, first_rcid: i64, last_rcid: i64, first_time: u8[20], last_time: u8[20], revision_time: u8[20] = [0; 20],
    events:        i64             = 0, kinds: u8 = 0, chain_ok: bool = true, held: bool = false,
    first_capture: i32, last_capture: i32,
}
fn change_number(node: json::Node?, key: u8[:]) -> i64 {
    let n, ok = json::as_i64(json::member(node, key)); return if ok { n } else { -1 };
}
fn change_text(node: json::Node?, key: u8[:]) -> const u8[:] {
    let s, ok = json::as_string(json::member(node, key)); return if ok { s } else { "" };
}
fn change_stamp(raw: u8[:]) -> u8[20] {
    var stamp: u8[20] = [0; 20]; if raw.len == 20 { stamp[..].copy_from(raw); } return stamp;
}
fn change_bool(out: u8[>..]&, value: bool) { out.append(if value { "true" } else { "false" }); }
fn change_cursor(out: u8[>..]&, through: u8[:], rcid: i64) {
    out.append("{\"through\":"); json::format_string(out, through); format(out, ",\"rcid\":", rcid, "}");
}
fn change_task_json(out: u8[>..]&, row: ChangeTask, names: u8[:], prior: Corpus?, eligible: bool) {
    out.append("{\"pageid\":"); if row.pageid > 0 { format(out, row.pageid); } else { out.append("null"); }
    if row.prior >= 0 && prior {
        let p = prior.pages[row.prior];
        format(out, ",\"prior_pageid\":", p.id, ",\"prior_revision\":", p.revision, ",\"prior_namespace\":", p.ns, ",\"prior_title\":");
        json::format_string(out, prior.corpus_title(p)); out.append(",\"prior_content_sha256\":"); corpus_json_digest(out, p.digest);
    } else { out.append(",\"prior_pageid\":null,\"prior_revision\":null,\"prior_namespace\":null,\"prior_title\":null,\"prior_content_sha256\":null"); }
    out.append(",\"last_observed_title\":"); if row.title_len > 0 { json::format_string(out, names[row.title_at..row.title_at + row.title_len]); } else { out.append("null"); }
    out.append(",\"last_observed_namespace\":"); if row.ns >= 0 { format(out, row.ns); } else { out.append("null"); }
    out.append(",\"last_observed_move_target\":null,\"move_target_namespace\":null");
    format(out, ",\"events\":", row.events, ",\"first_rcid\":", row.first_rcid, ",\"last_rcid\":", row.last_rcid,
        ",\"first_capture\":", row.first_capture, ",\"last_capture\":", row.last_capture, ",\"highest_observed_revision\":");
    if row.highest > 0 { format(out, row.highest); } else { out.append("null"); }
    out.append(",\"first_observed_timestamp\":"); json::format_string(out, row.first_time);
    out.append(",\"last_observed_timestamp\":"); json::format_string(out, row.last_time);
    out.append(",\"highest_revision_timestamp\":");
    if row.highest > 0 { json::format_string(out, row.revision_time); } else { out.append("null"); }
    out.append(",\"event_kinds\":["); var first = true;
    for name, i in ["edit", "new", "log", "other"] {
        if row.kinds & (1 as u8 << i) == 0 { continue; }
        if !first { out.push(','); } first = false; json::format_string(out, name);
    }
    let old = if prior && row.prior >= 0 { prior.pages[row.prior].revision } else { 0 };
    let noop = row.highest > 0 && old >= row.highest;
    let valid = !row.held && row.chain_ok && row.highest > 0;
    out.append("],\"status\":"); json::format_string(out, if !valid { "hold_unresolved_event_or_revision_chain" } else if noop { "observed_revision_already_captured_or_newer" } else { "refresh_revision" });
    out.append(",\"review_only\":true,\"generation_chain_ok\":"); change_bool(out, valid);
    out.append(",\"generation_eligible\":"); change_bool(out, eligible && valid && !noop); out.push('}');
}
fn plan_recent_changes(prior_corpus: Corpus?, window: ChangeWindow, batches: ChangeBatch[:], limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if window.site != corpus_site || !observed_timestamp(window.start) || !observed_timestamp(window.end) ||
        !observed_timestamp(window.prior.through) || compare(window.start, window.end) > 0 || window.prior.rcid < 0 ||
        batches.len == 0 || batches.len > 4096 || limit < 1 || limit > 100000 || byte_limit < 512 || byte_limit > 16 * 1024 * 1024 { return false; }
    let gap = compare(window.start, window.prior.through) > 0;
    let older = compare(window.end, window.prior.through) < 0;
    var tasks: ChangeTask[>..] = []; var names = str("");
    var by_id = dictionary<i64, i32> {}; var seen = dictionary<i64, u8[32]> {}; var pins: u8[32][>..] = [];
    var continuation = str(""); var rccontinue = str(""); var terminal = false; var total_bytes = 0;
    var last_time: u8[20] = [0; 20]; var last_rcid = 0; var max_rcid = window.prior.rcid;
    var duplicates = 0; var old_events = 0;
    for b, bi in batches {
        total_bytes += b.raw.len;
        if terminal || b.raw.len == 0 || b.raw.len > 64 * 1024 * 1024 || total_bytes > 512 * 1024 * 1024 ||
            !source::valid_utf8(b.raw) || b.request_continue != continuation || b.request_rccontinue != rccontinue { return false; }
        let pin = source::sha256_bytes(b.raw); if contains(pins, pin) { return false; } pins.push(pin);
        var nodes: json::Node[>..] = []; var decoded = str("");
        let root, error = json::parse(b.raw, nodes, decoded); let query = json::member(root, "query");
        let list = json::member(query, "recentchanges");
        if !profiling::snapshot_visible(root) || !profiling::snapshot_visible(query) || !profiling::snapshot_array(list) ||
            json::member(root, "warning") || json::member(root, "warnings") || json::member(root, "error") || json::member(root, "errors") { return false; }
        guard list else { return false; }
        var valid = true;
        json::each(list) { node =>
            if valid {
                let rcid = change_number(node, "rcid"); let when = str(change_text(node, "timestamp")); let kind = str(change_text(node, "type"));
                let visible = profiling::snapshot_visible(node);
                let key = if visible { change_number(node, "pageid") } else { 0 };
                let title = str(if visible { change_text(node, "title") } else { "" });
                let ns = if visible { change_number(node, "ns") } else { -1 };
                let rev = if visible { change_number(node, "revid") } else { -1 };
                let old = if visible { change_number(node, "old_revid") } else { -1 };
                if !profiling::snapshot_object(node) || rcid <= 0 || !observed_timestamp(when) ||
                    compare(when, window.start) < 0 || compare(when, window.end) > 0 || kind.len == 0 { valid = false; }
                else {
                    let is_edit = kind == "edit" || kind == "new";
                    let identity = visible && key > 0 && ns >= 0 && corpus_identity(title, ns, key, if rev > 0 { rev } else { 1 });
                    let exact = identity && is_edit && rev > 0 && ((kind == "new" && old == 0) || (kind == "edit" && old > 0 && old < rev));
                    let hash = source::sha256_bytes(str(key, "\t", title, "\t", ns, "\t", rev, "\t", old, "\t", when, "\t", kind, "\t", visible));
                    let earlier = seen.get(rcid);
                    if earlier {
                        if earlier != hash { valid = false; } else { duplicates++; }
                    } else if seen.count >= 2000000 || compare(when, last_time) < 0 || (when[..] == last_time[..] && rcid <= last_rcid) {
                        valid = false;
                    } else {
                        seen.insert(rcid, hash); last_time = change_stamp(when); last_rcid = rcid; max_rcid = max(max_rcid, rcid);
                        // Cursor overlap is not event history. Process all supplied
                        // unique events, even those before its declared watermark.
                        if compare(when, window.prior.through) < 0 || (when == window.prior.through && rcid <= window.prior.rcid) { old_events++; }
                        {
                            let task_id = if identity { key } else { -rcid };
                            let known = by_id.get(task_id);
                            let time = change_stamp(when);
                            if !known {
                                if tasks.len >= 2000000 { valid = false; }
                                else {
                                    var prior: i32 = -1; if prior_corpus && identity { let p = prior_corpus.ids.get(key); if p { prior = p; } }
                                    let at = names.len; names.append(title);
                                    by_id.insert(task_id, tasks.len as i32);
                                    tasks.push(ChangeTask { pageid: if identity { key } else { 0 }, prior: prior,
                                        title_at: at as i32, title_len: title.len as i32, ns: ns, first_rcid: rcid, last_rcid: rcid,
                                        first_time: time, last_time: time, first_capture: bi as i32, last_capture: bi as i32 });
                                }
                            }
                            if valid {
                                let task_index = by_id.get(task_id); guard task_index else { return false; }
                                let row = &tasks[task_index];
                                let existing = names[row.title_at..row.title_at + row.title_len];
                                if existing != title || row.ns != ns || !exact { row.held = true; }
                                row.events++; row.first_rcid = min(row.first_rcid, rcid); row.last_rcid = max(row.last_rcid, rcid); row.last_time = time; row.last_capture = bi as i32;
                                row.kinds |= if kind == "edit" { 1 } else if kind == "new" { 2 } else if kind == "log" { 4 } else { 8 };
                                if exact {
                                    let prior_revision = if prior_corpus && row.prior >= 0 { prior_corpus.pages[row.prior].revision } else { 0 };
                                    if row.prior >= 0 && prior_corpus && (prior_corpus.pages[row.prior].ns != ns || prior_corpus.corpus_title(prior_corpus.pages[row.prior]) != title) { row.held = true; }
                                    if row.highest == 0 {
                                        if rev > prior_revision && old != prior_revision { row.chain_ok = false; }
                                    } else if rev <= row.highest || (rev > prior_revision && old != max(prior_revision, row.highest)) { row.chain_ok = false; }
                                    if rev > row.highest { row.highest = rev; row.revision_time = time; }
                                }
                            }
                        }
                    }
                }
            }
        };
        if !valid { return false; }
        let next = json::member(root, "continue"); continuation.clear(); rccontinue.clear();
        if next {
            if !profiling::snapshot_object(next) { return false; }
            let a = change_text(next, "continue"); let r = change_text(next, "rccontinue");
            if a.len == 0 || r.len == 0 || a.len > 4096 || r.len > 4096 || (a == b.request_continue && r == b.request_rccontinue) { return false; }
            continuation.append(a); rccontinue.append(r);
        } else { terminal = true; }
    }
    // Preserve all task count information even when the caller's review
    // budget is small; cursor never advances on an incomplete plan.
    let emit = min(limit, tasks.len);
    var stage = str("{\"format\":\"maintainer.refresh_discovery.v1\",\"site\":");
    json::format_string(stage, window.site);
    stage.append(",\"site_binding\":\"declared\",\"retention_continuity\":\"not_established\",\"complete_namespace_claim\":false,\"publish_authorized\":false,\"window_start\":");
    json::format_string(stage, window.start); stage.append(",\"window_end\":"); json::format_string(stage, window.end);
    stage.append(",\"window_gap\":"); change_bool(stage, gap); stage.append(",\"older_window\":"); change_bool(stage, older);
    stage.append(",\"prior_cursor\":"); change_cursor(stage, window.prior.through, window.prior.rcid);
    let advance = terminal && !gap && !older && emit == tasks.len;
    stage.append(",\"next_cursor\":"); if advance { change_cursor(stage, window.end, max_rcid); } else { stage.append("null"); }
    stage.append(",\"capture_sha256\":[");
    for pin, i in pins { if i > 0 { stage.push(','); } corpus_json_digest(stage, pin); }
    stage.append("],\"coverage\":{\"terminal_response\":"); change_bool(stage, terminal);
    format(stage, ",\"included_tasks\":", emit, ",\"omitted_tasks\":", tasks.len - emit, ",\"unique_events\":", seen.count,
        ",\"duplicate_events\":", duplicates, ",\"prior_boundary_events\":", old_events, "},\"tasks\":[");
    for row, i in tasks[..emit] {
        if i > 0 { stage.push(','); } change_task_json(stage, row, names, prior_corpus, advance);
        if stage.len > byte_limit { return false; }
    }
    stage.append("]}\n");
    if stage.len > byte_limit { return false; } out.append(stage); return true;
}
