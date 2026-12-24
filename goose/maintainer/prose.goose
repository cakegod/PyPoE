namespace maintainer;
import std;
import json;
import math;
import dictionary;
import profiling;
import source;

// Query-specific lexical retrieval of source passages, not a proof of
// semantic claims. The graph supplies only a bounded ranking hint.
const prose_max_lines = 8;
const prose_max_span = 4096;
const prose_max_candidates = 500000;
struct ProseRange { start: i32, end: i32 }
struct ProseSpan {
    start:         i32, end: i32, first: i32, last: i32,
    section_start: i32 = 0, section_end: i32 = 0,
}
struct ProseSegmentation { blocked: i64 = 0, oversized: i64 = 0, malformed: bool = false }
struct ProseTerms { tf: u16[8] = [0, 0, 0, 0, 0, 0, 0, 0], tokens: i32 = 0, hits: i32 = 0 }
struct ProsePage {
    title:      const u8[:], ns: i64, revision: i64, snapshot: i32,
    graph_hint: bool = false, head: i32 = -1,
}
struct ProseCandidate {
    page:       i32, span: ProseSpan, terms: ProseTerms,
    title_hits: i32, section_hits: i32,
    lexical:    i64 = 0, graph_bonus: i64 = 0,
    next:       i32 = -1, text_offset: i64 = -1, section_offset: i64 = -1,
}
struct ProseHint { revision: i64, cited: bool = false, conflict: bool = false }
struct ProseCoverage {
    pages:      i64 = 0, articles: i64 = 0, nonarticles: i64 = 0, redirects: i64 = 0,
    malformed:  i64 = 0, blocked: i64 = 0, oversized: i64 = 0,
    passages:   i64 = 0, matches: i64 = 0, tokens: i64 = 0,
    hint_pages: i64 = 0, stale_hints: i64 = 0,
}

fn prose_namespace(ns: i64) -> bool {
    return ns == 0 || (ns >= 10000 && ns <= 10016 && ns % 2 == 0);
}
fn prose_standalone(text: u8[:], start: i64, end: i64) -> bool {
    var at = start - 1;
    while at >= 0 && text[at] != '\n' {
        if !is_space(text[at]) { return false; }
        at--;
    }
    at = end;
    while at < text.len && text[at] != '\n' {
        if !is_space(text[at]) { return false; }
        at++;
    }
    return true;
}
fn prose_spans<F>(text: u8[:]) -> ProseSegmentation {
    var result = ProseSegmentation {};
    var blocks:    ProseRange[>..<] = [];
    var line_ends: i32[>..]         = [];
    for c, i in text { if c == '\n' { line_ends.push((i + 1) as i32); } }
    if text.len > 0 && (line_ends.len == 0 || line_ends[line_ends.len - 1] != text.len) { line_ends.push(text.len as i32); }
    // Do not turn infobox fields, generated tables, or documentation
    // payloads into ordinary article prose. Inline markup remains source.
    let complete = each_construct(text, true) { span =>
        let markup = span.kind == WikiKind.Template || span.kind == WikiKind.Parameter || span.kind == WikiKind.TemplateData;
        let standalone = prose_standalone(text, span.start, span.end);
        if (markup && (span.end > line_ends[span.line - 1] || standalone)) ||
           (standalone && (span.kind == WikiKind.Link || span.kind == WikiKind.External)) {
            // Inner constructs arrive before their parents. Merge covered
            // ranges now rather than repeatedly scanning nested source.
            while blocks.len > 0 && blocks[blocks.len - 1].start >= span.start && blocks[blocks.len - 1].end <= span.end {
                blocks.pop();
            }
            blocks.push(ProseRange { span.start as i32, span.end as i32 });
        }
    };
    if !complete { result.malformed = true; return result; }
    var cursor = 0; var hidden_depth = 0; var hidden_start: i32 = 0;
    while cursor < text.len {
        if text[cursor] == '<' {
            let end = wiki_opaque(text, cursor, true);
            if end > text.len { result.malformed = true; return result; }
            if end > cursor {
                // Keep a visible single-line paragraph around an inline
                // comment/reference; scoring skips the opaque source.
                if contains(text[cursor..end], '\n') || prose_standalone(text, cursor, end) {
                    blocks.push(ProseRange { cursor as i32, end as i32 });
                }
                cursor = end; continue;
            }
            let tag_end, change, name = wiki_html(text, cursor);
            if tag_end > cursor && tag_end <= text.len {
                var hidden = false;
                for tag in ["includeonly", "noinclude", "onlyinclude", "script", "style", "table"] {
                    if wiki_equal_ci(name, tag) { hidden = true; break; }
                }
                if hidden && change > 0 {
                    if hidden_depth == 0 { hidden_start = cursor as i32; }
                    hidden_depth++;
                } else if hidden && change < 0 && hidden_depth > 0 {
                    hidden_depth--;
                    if hidden_depth == 0 { blocks.push(ProseRange { hidden_start, tag_end as i32 }); }
                }
                cursor = tag_end; continue;
            }
        }
        cursor++;
    }
    if hidden_depth != 0 { result.malformed = true; return result; }
    sort(blocks) { a, b => a.start < b.start };
    var block_at = 0; var table_depth = 0;
    var active = false; var span = ProseSpan { 0, 0, 0, 0 };
    var section_start: i32 = 0; var section_end: i32 = 0;
    fn flush() { if active { F(span); active = false; } }
    var start = 0;
    for bound, i in line_ends {
        let end = bound as i64; let line = (i + 1) as i32;
        let row = trim(text[start..end]);
        while block_at < blocks.len && blocks[block_at].end <= start { block_at++; }
        let hidden = block_at < blocks.len && blocks[block_at].start < end;
        var lead = start; while lead < end && is_space(text[lead]) { lead++; }
        let hidden_lead = hidden && blocks[block_at].start <= lead && blocks[block_at].end > lead;
        let heading = starts_with(row, "==") && ends_with(row, "==") && row.len >= 5;
        if !hidden_lead && starts_with(row, "{|") { table_depth++; }
        let preformatted = text[start] == ' ' || text[start] == '\t';
        let directive = starts_with(row, "__") && ends_with(row, "__");
        var blocked = hidden || table_depth > 0 || preformatted || directive || starts_with(row, "|") || starts_with(row, "!") || starts_with(row, "{|");
        if !hidden_lead && starts_with(row, "|}") && table_depth > 0 { table_depth--; blocked = true; }
        if !blocked && heading {
            flush(); section_start = start as i32;
            section_end = if end - start <= 512 { end as i32 } else { section_start };
        } else if blocked || row.len == 0 || end - start > prose_max_span {
            flush();
            if blocked { result.blocked++; }
            else if end - start > prose_max_span { result.oversized++; }
        } else {
            if active && (end - span.start > prose_max_span || line - span.first >= prose_max_lines) { flush(); }
            if !active {
                span = ProseSpan { start as i32, end as i32, line, line, section_start, section_end };
                active = true;
            } else { span.end = end as i32; span.last = line; }
        }
        start = end;
    }
    flush();
    if table_depth != 0 { result.malformed = true; }
    return result;
}

fn prose_terms(text: u8[:], words: const u8[:][:]) -> ProseTerms {
    var out = ProseTerms {};
    var templates: ProseRange[>..<] = [];
    // Inline template arguments are not necessarily displayed prose. Score
    // text outside balanced templates, but quote their original source.
    if find(text, "{{") >= 0 {
        let complete = each_construct(text) { span =>
            if span.kind == WikiKind.Template || span.kind == WikiKind.Parameter {
                while templates.len > 0 && templates[templates.len - 1].start >= span.start &&
                      templates[templates.len - 1].end <= span.end { templates.pop(); }
                templates.push(ProseRange { span.start as i32, span.end as i32 });
            }
        };
        if !complete { return out; }
    }
    var at = 0; var template = 0;
    while at < text.len {
        while template < templates.len && templates[template].end <= at { template++; }
        if template < templates.len && at >= templates[template].start {
            at = templates[template].end; template++; continue;
        }
        // Ignore opaque source, HTML attributes and template arguments,
        // but retain ordinary wiki link target/label lexical aliases.
        if text[at] == '<' {
            let opaque = wiki_opaque(text, at, true);
            if opaque > at { at = min(opaque, text.len); continue; }
            let end, kind, name = wiki_html(text, at);
            if end > at && end <= text.len { at = end; continue; }
        }
        if !token_byte(wiki_fold(text[at])) { at++; continue; }
        let start = at; at++;
        while at < text.len && token_byte(wiki_fold(text[at])) { at++; }
        out.tokens++;
        let token = text[start..at];
        for word, i in words {
            if wiki_equal_ci(token, word) {
                if out.tf[i] == 0 { out.hits++; }
                out.tf[i]++; break;
            }
        }
    }
    return out;
}
fn prose_hints(graph: u8[:], hints: dictionary<const u8[:], ProseHint>&) -> bool {
    if graph.len == 0 { return true; }
    var hits: PassageHit[>..] = []; var by_page = dictionary<const u8[:], i32> {};
    let ok, coverage = context_hits(graph, hits, by_page); if !ok { return false; }
    var owners = dictionary<i64, const u8[:]> {};
    fn observe(page: u8[:], revision: i64, cited: bool, conflict: bool) {
        let h: ProseHint& = hints.get_or_insert(page, ProseHint { revision });
        h.cited = h.cited || cited;
        if h.revision != revision || conflict { h.conflict = true; }
        let owner = owners.get_or_insert(revision, page);
        if owner != page {
            h.conflict = true;
            let previous = hints.get(owner); if previous { previous.conflict = true; }
        }
    }
    for h in hits {
        if h.status == SourceStatus.Game { continue; }
        let f = split(h.row, '\t');
        if h.page.len > 0 { observe(h.page, h.revision, true, f[14] == "conflict"); }
        if starts_with(f[5], "Page:") && f[6] == "revision" { observe(f[5][5..], canonical_natural(f[7][1..]), false, false); }
    }
    return true;
}
fn prose_score(terms: ProseTerms, weights: f64[:], average: f64, title_hits: i32, section_hits: i32) -> i64 {
    var score = 0.0;
    let norm = 1.2 * (0.25 + 0.75 * terms.tokens / max(average, 1.0));
    for weight, i in weights {
        let tf = terms.tf[i] as f64;
        if tf > 0.0 { score += weight * tf * 2.2 / (tf + norm); }
    }
    // A title/section occurrence is a useful context cue, not another
    // independent body hit. Saturate both bonuses.
    return max(1, floor(score * 1000.0 * (1.0 + 0.1 * (if title_hits > 0 { 1.0 } else { 0.0 }) +
        0.1 * (if section_hits > 0 { 1.0 } else { 0.0 }))) as i64);
}
fn prose_footer(out: u8[>..]&, c: ProseCoverage, candidates: i64, ranked: i64, included: i64) {
    format(out, "],\"coverage\":{\"pages\":", c.pages, ",\"article_pages\":", c.articles, ",\"nonarticle_pages\":", c.nonarticles,
        ",\"redirect_pages\":", c.redirects, ",\"malformed_markup_pages\":", c.malformed, ",\"markup_lines_skipped\":", c.blocked,
        ",\"oversized_lines_skipped\":", c.oversized, ",\"passages_considered\":", c.passages, ",\"matching_passages\":", c.matches,
        ",\"graph_hint_pages\":", c.hint_pages, ",\"stale_or_conflicting_hint_pages\":", c.stale_hints,
        ",\"candidate_cap_omitted\":", c.matches - candidates, ",\"row_limit_omitted\":", candidates - ranked,
        ",\"budget_omitted\":", ranked - included, ",\"included\":", included, "}}\n");
}
fn search_prose(snapshots: const u8[:][:], query: u8[:], graph_context: u8[:], limit: i64, limit_bytes: i64, out: u8[>..]&) -> bool {
    if snapshots.len == 0 || snapshots.len > 4096 || limit <= 0 || limit > 1000 || limit_bytes < 256 ||
       limit_bytes > context_max_bytes || query.len > 256 || !clean_field(query) || !source::valid_utf8(query) { return false; }
    var lower = str(trim(query)); to_lower(lower);
    var words: const u8[:][>..] = [];
    if !query_words(lower, words) { return false; }
    var hints = dictionary<const u8[:], ProseHint> {};
    if !prose_hints(graph_context, hints) { return false; }
    var pages: ProsePage[>..] = []; var candidates: ProseCandidate[>..] = [];
    var titles = str(""); var page_index = dictionary<const u8[:], i32> {}; var revisions = dictionary<i64, bool> {};
    var coverage = ProseCoverage {}; var df: i64[8] = [0, 0, 0, 0, 0, 0, 0, 0]; var batch = 0;
    for raw, snap in snapshots {
        batch += raw.len;
        if raw.len > context_max_snapshot || batch > context_max_batch || !source::valid_utf8(raw) { return false; }
        var accepted = true;
        let parsed = profiling::wiki_snapshot_pages(raw, true) { title, ns, revision, model, content =>
            let canonical = wiki_title(title);
            if !wiki_api_title_chars(title) || !wiki_api_title(ns, canonical) || !source::valid_utf8(title) ||
               !source::valid_utf8(content) || !source::valid_utf8(model) || content.len > context_max_page ||
               page_index.contains(canonical) || revisions.contains(revision) { accepted = false; }
            else {
                let at = titles.len; titles.append(canonical);
                let page = pages.len as i32;
                page_index.insert(titles[at..], page); revisions.insert(revision, true);
                let found = hints.get(canonical);
                var hint = false;
                if found && found.cited {
                    hint = !found.conflict && found.revision == revision;
                    if hint { coverage.hint_pages++; } else { coverage.stale_hints++; }
                }
                pages.push(ProsePage { titles[at..], ns, revision, snap as i32, hint });
                coverage.pages++;
                if ns < 0 || !prose_namespace(ns) || model != "wikitext" { coverage.nonarticles++; }
                else if wiki_redirect(content) >= 0 { coverage.redirects++; }
                else {
                    coverage.articles++;
                    let title_hits = prose_terms(canonical, words).hits;
                    let seg = prose_spans(content) { span =>
                        let body = prose_terms(content[span.start..span.end], words);
                        if body.tokens > 0 {
                            coverage.passages++; coverage.tokens += body.tokens;
                            if body.hits > 0 {
                                coverage.matches++;
                                for w in words.len { if body.tf[w] > 0 { df[w]++; } }
                                if candidates.len < prose_max_candidates {
                                    let section = prose_terms(content[span.section_start..span.section_end], words);
                                    candidates.push(ProseCandidate { page, span, body, title_hits, section.hits });
                                }
                            }
                        }
                    };
                    if seg.malformed { coverage.malformed++; }
                    coverage.blocked += seg.blocked; coverage.oversized += seg.oversized;
                }
            }
        };
        if !parsed || !accepted { return false; }
    }
    var weights: f64[>..] = [];
    for i in words.len {
        weights.push(log(1.0 + (coverage.passages as f64 - df[i] + 0.5) / (df[i] + 0.5)));
    }
    let average = coverage.tokens as f64 / max(coverage.passages, 1);
    var top: i32[>..<] = [];
    fn better(a: i32, b: i32) -> bool {
        let x = candidates[a]; let y = candidates[b];
        let xs = x.lexical + x.graph_bonus; let ys = y.lexical + y.graph_bonus;
        if xs != ys { return xs > ys; }
        if x.terms.hits != y.terms.hits { return x.terms.hits > y.terms.hits; }
        let order = compare(pages[x.page].title, pages[y.page].title);
        return if order != 0 { order < 0 } else { x.span.start < y.span.start };
    }
    for &candidate, i in candidates {
        candidate.lexical = prose_score(candidate.terms, weights, average, candidate.title_hits, candidate.section_hits);
        if pages[candidate.page].graph_hint { candidate.graph_bonus = max(1, candidate.lexical * 3 / 10); }
        if top.len == limit {
            if !better(i as i32, top[0]) { continue; }
            heap_pop(top) { a, b => better(b, a) };
        }
        heap_push(top, i as i32) { a, b => better(b, a) };
    }
    sort(top) { a, b => better(a, b) };
    var needed: bool[>..] = []; needed.resize(snapshots.len, false);
    for id in top {
        let c = &candidates[id]; let p = &pages[c.page];
        c.next = p.head; p.head = id; needed[p.snapshot] = true;
    }
    // Decode only the chosen snapshots again and copy just selected ranges.
    // The rank index and all source spans are offsets into the original
    // decoded page content, with no rewritten or reconstructed text.
    var quotes = str("");
    for raw, snap in snapshots {
        if !needed[snap] { continue; }
        let valid = profiling::wiki_snapshot_pages(raw, true) { title, ns, revision, model, content =>
            let found = page_index.get(wiki_title(title));
            if found {
                var id = pages[found].head;
                while id >= 0 {
                    let c = &candidates[id]; let range = c.span;
                    c.text_offset = quotes.len; quotes.append(content[range.start..range.end]);
                    c.section_offset = quotes.len; quotes.append(content[range.section_start..range.section_end]);
                    id = c.next;
                }
            }
        };
        if !valid { return false; }
    }
    var prefix = str("{\"format\":\"maintainer.prose.v1\",\"untrusted_data\":true,\"query\":");
    json::format_string(prefix, query); format(prefix, ",\"byte_limit\":", limit_bytes, ",\"graph_context\":");
    json::format_string(prefix, if graph_context.len > 0 { "ranking_hint" } else { "none" });
    prefix.append(",\"terms\":[");
    for w, i in words {
        if i > 0 { prefix.push(','); }
        prefix.append("{\"term\":"); json::format_string(prefix, w);
        format(prefix, ",\"document_frequency\":", df[i], ",\"idf_milli\":", floor(weights[i] * 1000.0) as i64, "}");
    }
    prefix.append("],\"results\":[");
    var results = str(""); var footer = str(""); var included = 0;
    prose_footer(footer, coverage, candidates.len, top.len, included);
    if prefix.len + footer.len > limit_bytes { return false; }
    for id in top {
        let c = candidates[id]; let p = pages[c.page]; let range = c.span;
        if c.text_offset < 0 || c.section_offset < 0 { return false; }
        var row = str("{\"rank\":", included + 1, ",\"page\":"); json::format_string(row, p.title);
        format(row, ",\"namespace\":", p.ns, ",\"revision\":", p.revision, ",\"start_byte\":", range.start, ",\"end_byte\":", range.end,
            ",\"first_line\":", range.first, ",\"last_line\":", range.last,
            ",\"source_status\":\"matched_snapshot\",\"confidence\":\"lexical_candidate\",\"untrusted_data\":true",
            ",\"lexical_score_milli\":", c.lexical, ",\"graph_boost_milli\":", c.graph_bonus, ",\"score_milli\":", c.lexical + c.graph_bonus,
            ",\"matched_terms\":", c.terms.hits, ",\"term_frequency\":[");
        for i in words.len { if i > 0 { row.push(','); } format(row, c.terms.tf[i]); }
        format(row, "],\"title_matches\":", c.title_hits, ",\"section_matches\":", c.section_hits, ",\"section\":");
        json::format_string(row, quotes[c.section_offset..c.section_offset + range.section_end - range.section_start]);
        row.append(",\"text\":"); json::format_string(row, quotes[c.text_offset..c.text_offset + range.end - range.start]);
        row.push('}');
        footer.clear(); prose_footer(footer, coverage, candidates.len, top.len, included + 1);
        if prefix.len + results.len + row.len + footer.len + (if included > 0 { 1 } else { 0 }) > limit_bytes { break; }
        if included > 0 { results.push(','); }
        results.append(row); included++;
    }
    footer.clear(); prose_footer(footer, coverage, candidates.len, top.len, included);
    out.append(prefix); out.append(results); out.append(footer);
    return true;
}
