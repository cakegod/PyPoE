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

enum SourceStatus { Game, Uncited, Missing, Stale, Metadata, OutOfRange, NotReproduced, Oversized, Present, Budget }
struct PassageHit {
    row:        const u8[:], page: const u8[:], revision: i64, line: i64,
    status:     SourceStatus, next: i32 = -1, passage: i32 = -1,
    confidence: u8                      = 0, revision_status: u8 = 0,
}
struct Passage {
    page:   const u8[:], revision: i64, first: i64, last: i64,
    offset: i64, size: i64, emitted: i64 = 0,
}
struct Window { first: i64, last: i64, passage: i32 }
struct ReviewedClaim { confidence: u8 = 0, revision_status: u8 = 0 }
struct ContextRevision { revision: i64, conflict: bool = false }
struct PackCounts {
    facts:         i64 = 0, passages: i64 = 0, source_rows: i64 = 0,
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
        NotReproduced => "citation_not_reproduced", Oversized => "line_too_large",
        Present => "matched_source", Budget => "budget_omitted",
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
        if canonical_natural(fields[0]) != hits.len + 1 || distance < 0 || distance > 6 ||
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
            let metadata = starts_with(fields[5], "Page:") && fields[6] == "revision";
            if metadata && (fields[7][0] != '=' || canonical_natural(fields[7][1..]) <= 0 || !context_title(fields[5][5..])) { return false, ""; }
            if cited {
                revision = canonical_natural(fields[10]); line = canonical_natural(fields[11]);
                if !context_title(page) || revision <= 0 || line < 0 ||
                   (confidence == 0 && starts_with(fields[5], "Page:") && fields[5][5..] != page) { return false, ""; }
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
fn context_page(hits: PassageHit[>..]&, head: i32, ns: i64, revision: i64, model: u8[:], content: u8[:],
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
    // Match the exact triple, page, revision, line and original qualifier
    // using the same scanners as index. Index only the requested witnesses
    // (not every source fact) and scan the freshly extracted proof once.
    fn evidence_key(h: PassageHit) -> u8[>..] {
        let f = split(h.row, '\t');
        return str(f[5], "\t", f[6], "\t", f[7], "\t", f[9], "\t", f[10], "\t", f[11], "\t", f[12]);
    }
    var requested = dictionary<const u8[:], bool> {};
    var keys = str("");
    for i in relevant {
        let key = evidence_key(hits[i]);
        if !requested.contains(key) {
            let at = keys.len; keys.append(key); requested.insert(keys[at..], false);
        }
    }
    fn verify() {
        var extracted = profiling::Facts {}; var evidence = str("");
        let reproduced = extract_wiki_page(extracted, evidence, hits[head].page, ns, revision, model, content);
        if reproduced {
            var rest: const u8[:] = evidence[..];
            while rest.len > 0 {
                let row, tail, more = split_once(rest, '\n'); rest = tail;
                let found = requested.get(row); if found { found = true; }
            }
        }
    }
    verify();
    sort(relevant) { a, b => hits[a].line < hits[b].line };
    var offsets: i32[>..] = [];
    offsets.push(0);
    for c, i in content { if c == '\n' { offsets.push((i + 1) as i32); } }
    let count = offsets.len;
    offsets.push(content.len as i32);
    fn size(first: i64, last: i64) -> i64 { return offsets[last + 1] - offsets[first]; }
    var windows: Window[>..] = [];
    for i in relevant {
        let h = &hits[i];
        if h.line > count { h.status = SourceStatus.OutOfRange; continue; }
        let matched = requested.get(evidence_key(h));
        if matched {
            if !matched { h.status = SourceStatus.NotReproduced; continue; }
        } else { h.status = SourceStatus.NotReproduced; continue; }
        let line = h.line - 1;
        if size(line, line) > passage_max_bytes { h.status = SourceStatus.Oversized; continue; }
        var first = line; var last = line;
        for j in passage_radius {
            if first > 0 && size(first - 1, last) <= passage_max_bytes { first--; }
            if last + 1 < count && size(first, last + 1) <= passage_max_bytes { last++; }
        }
        if windows.len > 0 {
            let prev = &windows[windows.len - 1];
            if first <= prev.last + 1 {
                let merged = max(last, prev.last);
                if merged - prev.first + 1 <= passage_max_lines && size(prev.first, merged) <= passage_max_bytes {
                    prev.last = merged; h.passage = prev.passage;
                } else if line <= prev.last { h.passage = prev.passage; }
                else { first = max(first, prev.last + 1); }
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
        let span = content[(offsets[window.first] as i64)..(offsets[window.last + 1] as i64)];
        bytes.append(span);
        passages.push(Passage { hits[head].page, revision, window.first + 1, window.last + 1, offset, span.len });
    }
}

// Every row is reviewed before output budgeting: a competing revision or
// weaker witness must not disappear because its row did not fit the pack.
// The original claim labels survive separately in the JSON as input data.
fn review_context(hits: PassageHit[>..]&) {
    var revisions = dictionary<const u8[:], ContextRevision> {};
    var owners = dictionary<i64, const u8[:]> {};
    fn observe(page: u8[:], revision: i64) {
        let own: ContextRevision& = revisions.get_or_insert(page, ContextRevision { revision });
        if own.revision != revision { own.conflict = true; }
        let owner = owners.get_or_insert(revision, page);
        if owner != page {
            own.conflict = true;
            let previous = revisions.get(owner); if previous { previous.conflict = true; }
        }
    }
    for h in hits {
        if h.status == SourceStatus.Game { continue; }
        if h.page.len > 0 { observe(h.page, h.revision); }
        let f = split(h.row, '\t');
        if starts_with(f[5], "Page:") && f[6] == "revision" { observe(f[5][5..], canonical_natural(f[7][1..])); }
    }
    var claims = dictionary<const u8[:], ReviewedClaim> {};
    fn triple(row: u8[:], f: const u8[:][:]) -> const u8[:] {
        var start = 0; for i in 5 { start += f[i].len + 1; }
        return row[start..start + f[5].len + f[6].len + f[7].len + 2];
    }
    for &h in hits {
        if h.status == SourceStatus.Game { continue; }
        let f = split(h.row, '\t');
        h.confidence = context_claim(f[13]) as u8;
        for label, i in revision_labels { if f[14] == label { h.revision_status = i as u8; } }
        let owner = if h.page.len > 0 { h.page } else if starts_with(f[5], "Page:") { f[5][5..] } else { "" };
        let observed = revisions.get(owner);
        if observed && observed.conflict { h.revision_status = 3; h.confidence = 2; }
        if h.status != SourceStatus.Present && h.status != SourceStatus.Metadata && h.status != SourceStatus.Oversized {
            h.confidence = 2;
            if h.status != SourceStatus.Uncited { h.revision_status = max(h.revision_status, 2); }
        }
        let claim: ReviewedClaim& = claims.get_or_insert(triple(h.row, f), ReviewedClaim {});
        claim.confidence = max(claim.confidence, h.confidence); claim.revision_status = max(claim.revision_status, h.revision_status);
    }
    for &h in hits {
        if h.status == SourceStatus.Game { continue; }
        let f = split(h.row, '\t');
        let claim = claims.get(triple(h.row, f)); guard claim else { abort("lost reviewed claim"); }
        h.confidence = claim.confidence; h.revision_status = claim.revision_status;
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
    context_fact_fields(out, h, passage, status);
}
fn context_fact_fields(out: u8[>..]&, h: PassageHit, passage: i64, status: SourceStatus) {
    let f = split(h.row, '\t');
    context_field(out, "source", f[5]); context_field(out, "predicate", f[6]); context_field(out, "target", f[7]);
    context_field(out, "target_kind", if f[7][0] == '=' { "literal" } else { "entity" });
    context_field(out, "origin", f[8]);
    out.append(",\"page\":");
    if h.page.len == 0 { out.append("null,\"revision\":null,\"line\":null"); }
    else { json::format_string(out, h.page); format(out, ",\"revision\":", h.revision, ",\"line\":", h.line); }
    context_field(out, "claim_confidence", f[12]);
    context_field(out, "input_confidence", f[13]); context_field(out, "input_revision_status", f[14]);
    context_field(out, "confidence", if h.status == SourceStatus.Game { "game_fact" } else { confidence_labels[h.confidence] });
    context_field(out, "revision_status", if h.status == SourceStatus.Game { "not_applicable" } else { revision_labels[h.revision_status] });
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
    json::format_string(out, bytes[p.offset..p.offset + p.size]);
    out.push('}');
}
fn context_footer(out: u8[>..]&, total: i64, c: PackCounts) {
    format(out, "],\"coverage\":{\"input_facts\":", total, ",\"included_facts\":", c.facts,
        ",\"omitted_facts\":", total - c.facts, ",\"passages\":", c.passages,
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
        _ => { next.unavailable++; },
    }
    return next;
}

fn prepare_context(hits: PassageHit[>..]&, by_page: dictionary<const u8[:], i32>&,
                   snapshots: const u8[:][:], passages: Passage[>..]&, bytes: u8[>..]&) -> bool {
    if snapshots.len > 4096 { return false; }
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
                if found { context_page(hits, found, ns, revision, model, content, passages, bytes); }
            }
        };
        if !parsed || !accepted { return false; }
    }
    review_context(hits);
    return true;
}

fn pack_context(retrieval_tsv: u8[:], snapshots: const u8[:][:], limit_bytes: i64, out: u8[>..]&) -> bool {
    return pack_context_with(retrieval_tsv, limit_bytes, out) { hits, pages, passages, bytes =>
        prepare_context(hits, pages, snapshots, passages, bytes)
    };
}

fn pack_context_with<F>(retrieval_tsv: u8[:], limit_bytes: i64, out: u8[>..]&) -> bool {
    if limit_bytes < 256 || limit_bytes > context_max_bytes { return false; }
    var hits: PassageHit[>..] = [];
    var by_page = dictionary<const u8[:], i32> {};
    let valid, coverage = context_hits(retrieval_tsv, hits, by_page); if !valid { return false; }
    var passages: Passage[>..] = []; var bytes = str("");
    if !F(hits, by_page, passages, bytes) { return false; }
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
            if id == 0 { id = counts.passages + 1; context_passage(quote, p, bytes, id); }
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
