namespace maintainer;
import std;
import json;
import dictionary;
import profiling;
import source;

// Context is a data envelope, not a prompt. Matching a saved page revision
// certifies the source range only; it cannot strengthen the original claim.
const context_max_bytes = 16 * 1024 * 1024;
const context_max_snapshot = 64 * 1024 * 1024;
const context_max_batch = 512 * 1024 * 1024;
const context_max_page = 4 * 1024 * 1024;
const passage_max_bytes = 4096;
const passage_max_lines = 9;
const passage_radius = 2;

enum SourceStatus { Game, Uncited, Missing, Stale, Metadata, OutOfRange, Oversized, Present, Budget }
struct PassageHit {
    row: const u8[:], page: const u8[:], revision: i64, line: i64,
    status: SourceStatus, next: i32 = -1, passage: i32 = -1,
}
struct Passage {
    page: const u8[:], revision: i64, first: i64, last: i64,
    offset: i64, size: i64, emitted: i64 = 0,
}
struct Window { first: i64, last: i64, passage: i32 }
struct PackCounts {
    facts: i64 = 0, passages: i64 = 0, source_rows: i64 = 0,
    metadata_rows: i64 = 0, unavailable: i64 = 0, budget: i64 = 0,
}

fn context_title(title: u8[:]) -> bool {
    return wiki_api_title_chars(title) && wiki_title(title) == title;
}
fn context_claim(label: u8[:]) -> i64 {
    for name, i in confidence_labels { if label == name { return i; } }
    return -1;
}
fn context_status(s: SourceStatus) -> const u8[:] {
    return match s {
        Game => "not_applicable", Uncited => "missing_citation", Missing => "missing_snapshot",
        Stale => "revision_mismatch", Metadata => "matched_metadata", OutOfRange => "line_out_of_range",
        Oversized => "line_too_large", Present => "matched_source", Budget => "budget_omitted",
    };
}

fn context_hits(input: u8[:], hits: PassageHit[>..]&, by_page: dictionary<const u8[:], i32>&) -> bool, const u8[:] {
    if input.len > max_fact_bytes || !starts_with(input, retrieval_header) || !ends_with(input, "\n") || !source::valid_utf8(input) { return false, ""; }
    var rest: const u8[:] = input[retrieval_header.len..];
    var truncated = false;
    while rest.len > 0 {
        let row, tail, more = split_once(rest, '\n'); rest = tail;
        if hits.len >= 1000 || row.len > 2 * max_row_bytes + 2048 { return false, ""; }
        let fields = split(row, '\t');
        if fields.len != 16 { return false, ""; }
        for field in fields { if field.len > 0 && !clean_field(field) { return false, ""; } }
        let distance = canonical_natural(fields[1]);
        if canonical_natural(fields[0]) != hits.len+1 || distance < 0 || distance > 6 ||
           !entity_id(fields[2]) || !contains(["exact_id", "exact_label", "lexical"], fields[3]) ||
           canonical_natural(fields[4]) <= 0 || !entity_id(fields[5]) || !clean_field(fields[6]) ||
           trim(fields[6]) != fields[6] || fields[7].len < 2 ||
           (fields[7][0] != '=' && !entity_id(fields[7])) ||
           !contains(["within_bounds", "truncated"], fields[15]) ||
           (hits.len > 0 && (fields[15] == "truncated") != truncated) { return false, ""; }
        truncated = fields[15] == "truncated";
        var status = SourceStatus.Uncited;
        var revision = 0; var line = -1;
        var next: i32 = -1;
        let page = fields[9];
        let cited = page.len > 0;
        if fields[8] == "game" {
            if cited || fields[10].len != 0 || fields[11].len != 0 ||
               fields[12] != "game_fact" || fields[13] != "game_fact" || fields[14] != "not_applicable" ||
               wiki_only_node(fields[5]) || wiki_only_node(fields[7]) { return false, ""; }
            status = SourceStatus.Game;
        } else if fields[8] == "wiki" {
            let claim = context_claim(fields[12]); let confidence = context_claim(fields[13]);
            if claim < 0 || confidence < claim || !contains(revision_labels, fields[14]) ||
               ((fields[14] == "unverified" || fields[14] == "conflict") && confidence != 2) ||
               (fields[14] == "missing" && confidence == 0) { return false, ""; }
            if cited {
                revision = canonical_natural(fields[10]); line = canonical_natural(fields[11]);
                if !context_title(page) || revision <= 0 || line < 0 ||
                   (confidence == 0 && starts_with(fields[5], "Page:") && fields[5][5..] != page) { return false, ""; }
                let metadata = starts_with(fields[5], "Page:") && fields[6] == "revision";
                if (line == 0 || metadata) && (!metadata || line != 0 || claim != 0 ||
                    fields[5][5..] != page || fields[7] != str("=", revision)) { return false, ""; }
                let head: i32& = by_page.get_or_insert(page, -1);
                next = head; head = hits.len as i32;
                status = SourceStatus.Missing;
            } else if fields[10].len != 0 || fields[11].len != 0 ||
                claim != 2 || confidence != 2 || fields[14] != "missing" { return false, ""; }
        } else { return false, ""; }
        hits.push(PassageHit { row, page, revision, line, status, next });
    }
    return true, if hits.len == 0 { "no_hits" } else if truncated { "truncated" } else { "within_bounds" };
}

// Build a single line-offset index on demand for each cited source. Windows
// are non-overlapping: merge neighbors when the bound allows; otherwise keep
// the previous range and start after it. A long cited line is never clipped.
fn context_page(hits: PassageHit[>..]&, head: i32, revision: i64, content: u8[:],
                passages: Passage[>..]&, bytes: u8[>..]&) {
    var relevant: i32[>..] = [];
    var at = head;
    while at >= 0 {
        let h = &hits[at];
        if h.revision != revision { h.status = SourceStatus.Stale; }
        else if h.line == 0 { h.status = SourceStatus.Metadata; }
        else { relevant.push(at); }
        at = h.next;
    }
    if relevant.len == 0 { return; }
    sort(relevant) { a, b => hits[a].line < hits[b].line };
    var offsets: i32[>..] = [];
    offsets.push(0);
    for c, i in content { if c == '\n' { offsets.push((i+1) as i32); } }
    let count = offsets.len;
    offsets.push(content.len as i32);
    fn size(first: i64, last: i64) -> i64 { return offsets[last+1] - offsets[first]; }
    var windows: Window[>..] = [];
    for i in relevant {
        let h = &hits[i];
        if h.line > count { h.status = SourceStatus.OutOfRange; continue; }
        let line = h.line - 1;
        if size(line, line) > passage_max_bytes { h.status = SourceStatus.Oversized; continue; }
        var first = line; var last = line;
        for j in passage_radius {
            if first > 0 && size(first-1, last) <= passage_max_bytes { first--; }
            if last+1 < count && size(first, last+1) <= passage_max_bytes { last++; }
        }
        if windows.len > 0 {
            let prev = &windows[windows.len-1];
            if first <= prev.last + 1 {
                let merged = max(last, prev.last);
                if merged-prev.first+1 <= passage_max_lines && size(prev.first, merged) <= passage_max_bytes {
                    prev.last = merged; h.passage = prev.passage;
                } else if line <= prev.last { h.passage = prev.passage; }
                else { first = max(first, prev.last+1); }
            }
        }
        if h.passage < 0 {
            h.passage = (passages.len + windows.len) as i32;
            windows.push(Window { first, last, h.passage });
        }
        h.status = SourceStatus.Present;
    }
    // Hold only selected source slices, not copies of entire wiki pages.
    for window in windows {
        let offset = bytes.len;
        let span = content[(offsets[window.first] as i64)..(offsets[window.last+1] as i64)];
        bytes.append(span);
        passages.push(Passage { hits[head].page, revision, window.first+1, window.last+1, offset, span.len });
    }
}

fn context_field(out: u8[>..]&, name: u8[:], value: u8[:]) {
    out.push(','); json::format_key(out, name); json::format_string(out, value);
}
fn context_fact(out: u8[>..]&, h: PassageHit, passage: i64, status: SourceStatus) {
    let f = split(h.row, '\t');
    format(out, "{\"rank\":", f[0], ",\"distance\":", f[1]);
    context_field(out, "matched_entity", f[2]); context_field(out, "match_kind", f[3]);
    format(out, ",\"match_count\":", f[4]);
    context_field(out, "source", f[5]); context_field(out, "predicate", f[6]); context_field(out, "target", f[7]);
    context_field(out, "target_kind", if f[7][0] == '=' { "literal" } else { "entity" });
    context_field(out, "origin", f[8]);
    out.append(",\"page\":");
    if h.page.len == 0 { out.append("null,\"revision\":null,\"line\":null"); }
    else { json::format_string(out, h.page); format(out, ",\"revision\":", h.revision, ",\"line\":", h.line); }
    context_field(out, "claim_confidence", f[12]); context_field(out, "confidence", f[13]); context_field(out, "revision_status", f[14]);
    context_field(out, "snapshot_status", context_status(status));
    out.append(",\"passage\":");
    if passage > 0 { format(out, passage); } else { out.append("null"); }
    out.push('}');
}
fn context_passage(out: u8[>..]&, p: Passage, bytes: u8[:], id: i64) {
    format(out, "{\"id\":", id);
    context_field(out, "page", p.page);
    format(out, ",\"revision\":", p.revision, ",\"first_line\":", p.first, ",\"last_line\":", p.last,
        ",\"untrusted_data\":true,\"text\":");
    json::format_string(out, bytes[p.offset..p.offset+p.size]);
    out.push('}');
}
fn context_footer(out: u8[>..]&, total: i64, c: PackCounts) {
    format(out, "],\"coverage\":{\"input_facts\":", total, ",\"included_facts\":", c.facts,
        ",\"omitted_facts\":", total-c.facts, ",\"passages\":", c.passages,
        ",\"source_rows\":", c.source_rows, ",\"metadata_rows\":", c.metadata_rows,
        ",\"unavailable_wiki_rows\":", c.unavailable, ",\"budget_omitted_source_rows\":", c.budget, "}}\n");
}
fn context_counts(c: PackCounts, status: SourceStatus, new_passage: bool) -> PackCounts {
    var next = c; next.facts++;
    if new_passage { next.passages++; }
    match status {
        Present => { next.source_rows++; },
        Metadata => { next.metadata_rows++; },
        Budget => { next.budget++; },
        Game => {},
        _ => { next.unavailable++; }
    }
    return next;
}

fn pack_context(retrieval_tsv: u8[:], snapshots: const u8[:][:], limit_bytes: i64, out: u8[>..]&) -> bool {
    if limit_bytes < 256 || limit_bytes > context_max_bytes || snapshots.len > 4096 { return false; }
    var hits: PassageHit[>..] = [];
    var by_page = dictionary<const u8[:], i32> {};
    let valid, coverage = context_hits(retrieval_tsv, hits, by_page); if !valid { return false; }
    var passages: Passage[>..] = []; var bytes = str("");
    var seen = dictionary<const u8[:], bool> {}; var revisions = dictionary<i64, bool> {};
    var titles = str(""); var batch = 0;
    for raw in snapshots {
        batch += raw.len;
        if raw.len > context_max_snapshot || batch > context_max_batch || !source::valid_utf8(raw) { return false; }
        var accepted = true;
        let parsed = profiling::wiki_snapshot_pages(raw, true) { title, ns, revision, model, content =>
            let canonical = wiki_title(title);
            if !wiki_api_title_chars(title) || !source::valid_utf8(title) || !source::valid_utf8(content) ||
               !wiki_api_title(ns, canonical) ||
               content.len > context_max_page || seen.contains(canonical) || revisions.contains(revision) ||
               !contains(["wikitext", "Scribunto", "css", "javascript"], model) {
                accepted = false;
            } else {
                let at = titles.len; titles.append(canonical);
                seen.insert(titles[at..], true); revisions.insert(revision, true);
                let found = by_page.get(canonical);
                if found { context_page(hits, found, revision, content, passages, bytes); }
            }
        };
        if !parsed || !accepted { return false; }
    }
    var facts_json = str(""); var passages_json = str(""); var footer = str("");
    let prefix = str("{\"format\":\"maintainer.context.v1\",\"untrusted_data\":true,\"byte_limit\":", limit_bytes,
                     ",\"retrieval_coverage\":\"", coverage, "\",\"facts\":[");
    let middle = "],\"passages\":[";
    var counts = PackCounts {};
    context_footer(footer, hits.len, counts);
    let overhead = prefix.len + middle.len;
    if overhead + footer.len > limit_bytes { return false; }
    for h in hits {
        var row = str(""); var quote = str(""); var id: i64 = 0;
        var status = h.status;
        if status == SourceStatus.Present {
            let p = passages[h.passage];
            id = p.emitted;
            if id == 0 { id = counts.passages+1; context_passage(quote, p, bytes, id); }
        }
        context_fact(row, h, id, status);
        var next = context_counts(counts, status, quote.len > 0);
        footer.clear(); context_footer(footer, hits.len, next);
        fn fits() -> bool {
            return overhead + footer.len + facts_json.len + row.len + passages_json.len + quote.len +
                (if facts_json.len > 0 { 1 } else { 0 }) +
                (if passages_json.len > 0 && quote.len > 0 { 1 } else { 0 }) <= limit_bytes;
        }
        if !fits() && quote.len > 0 {
            // Keep the triple, but disclose that the source range was omitted.
            status = SourceStatus.Budget; quote.clear(); row.clear(); id = 0;
            context_fact(row, h, id, status);
            next = context_counts(counts, status, false);
            footer.clear(); context_footer(footer, hits.len, next);
        }
        if !fits() { break; }
        if facts_json.len > 0 { facts_json.push(','); }
        facts_json.append(row);
        if quote.len > 0 {
            if passages_json.len > 0 { passages_json.push(','); }
            passages_json.append(quote);
            passages[h.passage].emitted = id;
        }
        counts = next;
    }
    footer.clear(); context_footer(footer, hits.len, counts);
    out.append(prefix); out.append(facts_json); out.append(middle); out.append(passages_json); out.append(footer);
    return true;
}
