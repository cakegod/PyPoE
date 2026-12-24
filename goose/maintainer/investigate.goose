namespace maintainer;
import .retrieval;
import .passages;
import .prose;
import dictionary;
import source;
import json;
import std;

// One validated graph and one source verification pass; exact witness
// sharing never merges per-query routes, provenance, or confidence claims.
const investigation_max_queries = 32;
const investigation_max_rows = 1000;
const investigation_max_prose = 4;
const investigation_max_request_bytes = 32768;
struct InvestigationQuery {
    query: const u8[:], limit: i64, prose_query: const u8[:] = "", prose_limit: i64 = 0,
}
struct InvestigationTrace { route: const u8[:], evidence: i32, ready: i32 = 0 }
struct InvestigationState { first: i32, count: i32, ok: bool, truncated: bool = false, match_count: i64 = 0 }

fn investigation_fact(out: u8[>..]&, h: PassageHit, id: i64, passage: i64, status: SourceStatus) {
    format(out, "{\"id\":", id);
    context_fact_fields(out, h, passage, status);
}
fn investigation_trace(out: u8[>..]&, trace: InvestigationTrace, query: i64, id: i64) {
    let f = split(trace.route, '\t');
    format(out, "{\"query\":", query, ",\"rank\":", f[0], ",\"distance\":", f[1]);
    context_field(out, "matched_entity", f[2]); context_field(out, "match_kind", f[3]);
    format(out, ",\"match_count\":", f[4], ",\"evidence\":", id, "}");
}
fn investigation_summary(out: u8[>..]&, r: InvestigationQuery, s: InvestigationState, traces: InvestigationTrace[:], hits: PassageHit[:], i: i64) {
    var conflict = false; var uncertain = false; var unavailable = false;
    var citation: i32 = -1;
    for trace in traces[s.first..s.first + s.count] {
        let h = hits[trace.evidence]; if h.status == SourceStatus.Game { continue; }
        if h.revision_status == 3 { conflict = true; }
        if h.confidence != 0 {
            uncertain = true;
            if citation < 0 && h.page.len > 0 { citation = trace.evidence; }
        }
        if h.status != SourceStatus.Present && h.status != SourceStatus.Metadata { unavailable = true; }
    }
    format(out, "{\"index\":", i + 1); context_field(out, "query", r.query);
    format(out, ",\"limit\":", r.limit, ",\"ok\":", if s.ok { "true" } else { "false" });
    if r.prose_query.len > 0 || r.prose_limit != 0 {
        context_field(out, "prose_query", r.prose_query); format(out, ",\"prose_limit\":", r.prose_limit);
    }
    context_field(out, "coverage", if !s.ok { "invalid_query" } else if s.count == 0 { "no_hits" } else if s.truncated { "truncated" } else { "within_bounds" });
    format(out, ",\"match_count\":", s.match_count, ",\"retrieved_rows\":", s.count,
        ",\"ambiguous\":", if s.match_count > 1 { "true" } else { "false" }, ",\"conflicting_revision\":", if conflict { "true" } else { "false" },
        ",\"uncertain_wiki_evidence\":", if uncertain { "true" } else { "false" }, ",\"unavailable_source\":", if unavailable { "true" } else { "false" },
        ",\"followups\":[");
    if citation >= 0 {
        let h = hits[citation]; out.append("{\"kind\":\"verify_source_revision\",\"reason\":\"uncertain_wiki_claim\"");
        context_field(out, "page", h.page); format(out, ",\"revision\":", h.revision, "}");
    } else if !s.ok || s.count == 0 {
        out.append("{\"kind\":\"review_query\",\"reason\":\"no_verified_match_in_supplied_index\"}");
    } else if s.truncated {
        out.append("{\"kind\":\"narrow_query\",\"reason\":\"bounded_neighborhood\"}");
    }
    out.append("]}");
}
fn investigation_footer(out: u8[>..]&, states: InvestigationState[:], traces: InvestigationTrace[:], total: i64, c: PackCounts, reserve: bool = false) {
    format(out, "],\"coverage\":{\"retrieved_rows\":", traces.len, ",\"unique_evidence\":", total,
        ",\"included_evidence\":", if reserve { total } else { c.facts }, ",\"omitted_evidence\":", if reserve { total } else { total - c.facts },
        ",\"passages\":", c.passages, ",\"matched_source_rows\":", c.source_rows, ",\"metadata_rows\":", c.metadata_rows,
        ",\"unavailable_wiki_rows\":", c.unavailable, ",\"budget_omitted_source_rows\":", c.budget, ",\"queries\":[");
    var with_hits = 0; var with_first = 0;
    for s, i in states {
        if i > 0 { out.push(','); }
        var retained = 0;
        for t in traces[s.first..s.first + s.count] { if t.ready > c.facts { break; } retained++; }
        if s.count > 0 { with_hits++; if retained > 0 { with_first++; } }
        format(out, "{\"index\":", i + 1, ",\"retained_rows\":", if reserve { s.count } else { retained },
            ",\"omitted_rows\":", if reserve { s.count } else { s.count - retained }, "}");
    }
    format(out, "],\"first_rank_queries\":", with_hits, ",\"first_rank_retained_queries\":", if reserve { with_hits } else { with_first },
        ",\"first_rank_omitted_queries\":", if reserve { with_hits } else { with_hits - with_first }, "}}\n");
}

fn investigate(game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], snapshots: const u8[:][:], requests: InvestigationQuery[:],
               row_budget: i64, byte_budget: i64, out: u8[>..]&) -> bool {
    return investigate_with(game_facts, wiki_facts, evidence, snapshots, requests, row_budget, byte_budget, out) { hits, pages, passages, bytes =>
        prepare_context(hits, pages, snapshots, passages, bytes)
    };
}
fn investigate_with<F>(game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], snapshots: const u8[:][:], requests: InvestigationQuery[:],
                      row_budget: i64, byte_budget: i64, out: u8[>..]&) -> bool {
    if requests.len == 0 || requests.len > investigation_max_queries || row_budget <= 0 || row_budget > investigation_max_rows ||
       byte_budget < 256 || byte_budget > context_max_bytes || snapshots.len > 4096 { return false; }
    var rows = 0; var request_bytes = 0; var prose_count = 0; var batch: RetrievalQuery[>..] = [];
    for r in requests {
        request_bytes += r.query.len + r.prose_query.len;
        if request_bytes > investigation_max_request_bytes || !source::valid_utf8(r.query) || !source::valid_utf8(r.prose_query) { return false; }
        if r.limit > 0 && r.limit <= 1000 { rows += r.limit; }
        if r.prose_limit > 0 && r.prose_limit <= 1000 { rows += r.prose_limit; }
        if r.prose_query.len > 0 || r.prose_limit != 0 { prose_count++; }
        batch.push(RetrievalQuery { r.query, r.limit });
    }
    if rows > row_budget || prose_count > investigation_max_prose { return false; }
    var union = str(retrieval_header); var keys = dictionary<const u8[:], i32> {};
    var routes = str(""); var traces: InvestigationTrace[>..] = []; var states: InvestigationState[>..] = [];
    var accepted = true;
    let loaded = retrieve_many(game_facts, wiki_facts, evidence, batch) { i, ok, result =>
        var s = InvestigationState { traces.len as i32, 0, ok };
        if ok && accepted {
            var rest: const u8[:] = result[retrieval_header.len..];
            while rest.len > 0 && accepted {
                let row, tail, more = split_once(rest, '\n'); rest = tail;
                let f = split(row, '\t');
                var start = 0; for k in 5 { start += f[k].len + 1; }
                let witness = row[start..row.len - f[15].len - 1];
                var id: i32 = 0; let found = keys.get(witness);
                if found { id = found; }
                else {
                    if union.len > max_fact_bytes - row.len - 20 { accepted = false; break; }
                    id = keys.count as i32;
                    format(union, id + 1, "\t", row[f[0].len + 1..start]);
                    let at = union.len; union.append(witness); keys.insert(union[at..], id);
                    union.append("\ttruncated\n");
                }
                let at = routes.len; routes.append(row[..start - 1]);
                traces.push(InvestigationTrace { routes[at..], id });
                s.count++; s.match_count = canonical_natural(f[4]); s.truncated = f[15] == "truncated";
            }
        }
        states.push(s);
    };
    if !loaded || !accepted || states.len != requests.len { return false; }
    var hits: PassageHit[>..] = []; var by_page = dictionary<const u8[:], i32> {};
    let checked, ignored = context_hits(union, hits, by_page); if !checked { return false; }
    var passages: Passage[>..] = []; var source_bytes = str("");
    if !F(hits, by_page, passages, source_bytes) { return false; }
    // Rank-major first occurrence assigns the compact evidence IDs. Each
    // trace prefix becomes available only when all preceding IDs fit.
    var order: i32[>..] = []; var rank_of: i32[>..] = []; rank_of.resize(hits.len, 0);
    var first_layer = 0; var largest = 0;
    for s in states { largest = max(largest, s.count); }
    for rank in largest {
        for s in states {
            if rank >= s.count { continue; }
            let id = traces[s.first + rank].evidence;
            if rank_of[id] == 0 { order.push(id); rank_of[id] = order.len as i32; }
        }
        if rank == 0 { first_layer = order.len; }
    }
    var prefix = str("{\"format\":\"maintainer.investigation.v1\",\"untrusted_data\":true,\"packing_policy\":\"rank_major_query_prefixes\",\"row_budget\":",
          row_budget, ",\"byte_limit\":", byte_budget, ",\"queries\":[");
    for s, i in states {
        if i > 0 { prefix.push(','); }
        investigation_summary(prefix, requests[i], s, traces, hits, i);
    }
    prefix.append("],\"prose\":[");
    let evidence_start = "],\"evidence\":["; let passage_start = "],\"passages\":["; let trace_start = "],\"trace\":[";
    var footer = str(""); let reserve = PackCounts { hits.len, hits.len, hits.len, hits.len, hits.len, hits.len };
    investigation_footer(footer, states, traces, hits.len, reserve, true);
    let fixed = evidence_start.len + passage_start.len + trace_start.len + footer.len;
    if prefix.len + fixed + prose_count * 96 > byte_budget { return false; }
    let prose_bytes = (byte_budget - prefix.len - fixed - prose_count * 96) / max(prose_count, 1) / (if hits.len == 0 { 1 } else { 3 });
    var prose_written = 0;
    for r, i in requests {
        if r.prose_query.len == 0 && r.prose_limit == 0 { continue; }
        if prose_written > 0 { prefix.push(','); } prose_written++;
        format(prefix, "{\"index\":", i + 1);
        var result = str(""); var status: const u8[:] = "invalid_query";
        if r.prose_query.len > 0 && r.prose_query.len <= 256 && r.prose_limit > 0 && r.prose_limit <= 1000 {
            if snapshots.len == 0 { status = "no_snapshots"; }
            else if prose_bytes < 256 { status = "budget_omitted"; }
            else {
                // A lexical ranking hint may use only reproduced, nonconflicting
                // source witnesses of this query (never merely supplied claims).
                var hint = str(retrieval_header); var rank = 0; let s = states[i];
                for trace in traces[s.first..s.first + s.count] {
                    let h = hits[trace.evidence];
                    if (h.status != SourceStatus.Present && h.status != SourceStatus.Metadata) || h.revision_status != 0 { continue; }
                    rank++;
                    let _, tail, more = split_once(h.row, '\t');
                    format(hint, rank, "\t", tail, "\n");
                }
                if search_prose(snapshots, r.prose_query, if rank > 0 { hint[..] } else { "" }, r.prose_limit, prose_bytes, result) { status = "included"; }
                else { status = "unavailable_or_budget"; }
            }
        }
        context_field(prefix, "status", status); prefix.append(",\"result\":");
        if status == "included" { prefix.append(trim_end(result)); } else { prefix.append("null"); }
        prefix.push('}');
    }
    if prefix.len + fixed > byte_budget { return false; }

    // Precompute exact serialized trace costs per newly affordable prefix.
    // Count one separator per included row (a conservative one-byte margin).
    var trace_cost: i64[>..] = []; trace_cost.resize(hits.len + 1, 0);
    for s, i in states {
        var ready: i32 = 0;
        for &t in traces[s.first..s.first + s.count] {
            ready = max(ready, rank_of[t.evidence]); t.ready = ready;
            var row = str(""); investigation_trace(row, t, i + 1, rank_of[t.evidence]);
            trace_cost[ready] += row.len + 1;
        }
    }
    for i in 1..trace_cost.len { trace_cost[i] += trace_cost[i - 1]; }
    var minimum: i64[>..] = []; minimum.push(0);
    for id, i in order {
        var row = str(""); let h = hits[id];
        investigation_fact(row, h, i + 1, 0, if h.status == SourceStatus.Present { SourceStatus.Budget } else { h.status });
        minimum.push(minimum[i] + row.len + 1);
    }
    // Reserve all affordable first-rank witness+trace envelopes before a
    // large passage from an early request is allowed to consume their bytes.
    var floor = 0;
    for i in 1..first_layer + 1 {
        if prefix.len + fixed + minimum[i] + trace_cost[i] > byte_budget { break; }
        floor = i;
    }
    var facts_json = str(""); var passages_json = str(""); var counts = PackCounts {};
    for id, i in order {
        let h = hits[id]; var row = str(""); var quote = str(""); var passage = 0; var status = h.status;
        if status == SourceStatus.Present {
            let p = passages[h.passage]; passage = p.emitted;
            if passage == 0 { passage = counts.passages + 1; context_passage(quote, p, source_bytes, passage); }
        }
        investigation_fact(row, h, i + 1, passage, status);
        fn fits() -> bool {
            let n = i + 1; let keep = max(n, floor);
            return prefix.len + fixed + facts_json.len + passages_json.len + row.len + quote.len + 2 +
                minimum[keep] - minimum[n] + trace_cost[keep] <= byte_budget;
        }
        if !fits() && quote.len > 0 {
            quote.clear(); row.clear(); passage = 0; status = SourceStatus.Budget;
            investigation_fact(row, h, i + 1, passage, status);
        }
        if !fits() { break; }
        if facts_json.len > 0 { facts_json.push(','); } facts_json.append(row);
        if quote.len > 0 {
            if passages_json.len > 0 { passages_json.push(','); }
            passages_json.append(quote); passages[h.passage].emitted = passage;
        }
        counts = context_counts(counts, status, quote.len > 0);
    }
    var trace_json = str("");
    for s, i in states {
        for t in traces[s.first..s.first + s.count] {
            if t.ready > counts.facts { break; }
            if trace_json.len > 0 { trace_json.push(','); }
            investigation_trace(trace_json, t, i + 1, rank_of[t.evidence]);
        }
    }
    footer.clear(); investigation_footer(footer, states, traces, hits.len, counts);
    let size = prefix.len + evidence_start.len + facts_json.len + passage_start.len + passages_json.len + trace_start.len + trace_json.len + footer.len;
    if size > byte_budget { return false; }
    out.append(prefix); out.append(evidence_start); out.append(facts_json); out.append(passage_start); out.append(passages_json);
    out.append(trace_start); out.append(trace_json); out.append(footer); return true;
}
