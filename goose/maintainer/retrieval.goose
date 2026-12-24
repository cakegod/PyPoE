namespace maintainer;
import std;
import dictionary;
import profiling from "../profiling";
import source from "../source";

// GraphRAG foundation: bounded, deterministic evidence retrieval, not
// generated explanations. The TSV is untrusted data, never executable advice.
const max_fact_bytes = 134217728;
const max_fact_rows = 2000000;
const max_row_bytes = 65536;
const max_seeds = 8;
const max_visits = 64;
const max_links = 16;
const max_literals = 8;
const retrieval_header = "rank\tdistance\tmatched_entity\tmatch_kind\tmatch_count\tsource\tpredicate\ttarget\torigin\tpage\trevision\tline\tclaim_confidence\tconfidence\trevision_status\tcoverage\n";
const evidence_header = "source\trelation\ttarget\tpage\trevision\tline\tconfidence";

struct Alias { node: i32, text: const u8[:] }
struct Citations {
    direct: i32 = -1, second: i32 = -1, candidate: i32 = -1, unresolved: i32 = -1,
    omitted: bool = false, confidence: u8 = 0, revision_status: u8 = 0,
}
struct RetrievedRevision { metadata: i64 = 0, observed: i64 = 0, witnessed: bool = false, conflict: bool = false }
const confidence_labels = ["direct", "candidate", "unresolved"];
const revision_labels = ["verified", "missing", "unverified", "conflict"];
root struct Retrieval {
    input_rows: i64 = 0,
    origins: u8[>..] = [],
    literal_head: i32[>..] = [], literal_next: i32[>..] = [],
    aliases: Alias[>..] = [],
    citation_of: i32[>..] = [], citations: Citations[>..] = [],
    evidence: const u8[:][>..] = [],
    revisions: dictionary<const u8[:], RetrievedRevision> = dictionary<const u8[:], RetrievedRevision> {},
}

fn clean_field(text: u8[:]) -> bool {
    if text.len == 0 { return false; }
    for c in text { if c < 32 || c == 127 { return false; } }
    return true;
}
fn entity_id(text: u8[:]) -> bool {
    let kind, id, valid = split_once(text, ':');
    if !valid || kind.len == 0 || kind.len > 64 || id.len == 0 || trim(text) != text || !clean_field(id) { return false; }
    for c in kind {
        if !(c >= 'A' && c <= 'Z') && !(c >= 'a' && c <= 'z') && !(c >= '0' && c <= '9') && c != '_' { return false; }
    }
    return true;
}

fn wiki_only_node(entity: u8[:]) -> bool {
    for kind in ["Page:", "CargoTable:", "CargoField:", "CSSClass:", "CSSId:", "ResourceLoader:", "Article:"] {
        if starts_with(entity, kind) { return true; }
    }
    return false;
}
fn canonical_natural(text: u8[:]) -> i64 {
    if text.len == 0 || (text.len > 1 && text[0] == '0') { return -1; }
    for c in text { if c < '0' || c > '9' { return -1; } }
    let n, ok = parse_int(text); return if ok { n } else { -1 };
}
fn retrieved_revision(ix: Retrieval&, page: u8[:]) -> u8 {
    let claim = ix.revisions.get(page);
    if !claim { return 1; }
    if claim.conflict { return 3; }
    if claim.metadata == 0 { return 1; }
    return if claim.witnessed { 0 } else { 2 };
}

// Reuse the compact snapshot indexes. Store literals in a separate adjacency
// list so retrieving a node's properties never rescans the complete corpus.
fn scan_facts(ix: Retrieval&, s: profiling::Snapshot&, input: u8[:], origin: u8) -> bool {
    var tail: const u8[:] = input;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        if row.len == 0 { continue; }
        ix.input_rows++;
        if row.len > max_row_bytes || ix.input_rows > max_fact_rows { return false; }
        let entity, suffix, ok = split_once(row, '\t');
        let predicate, target, valid = split_once(suffix, '\t');
        let literal = starts_with(target, "=");
        if !ok || !valid || !entity_id(entity) || !clean_field(predicate) || trim(predicate) != predicate ||
            !clean_field(target) || target.len < 2 || (!literal && !entity_id(target)) { return false; }
        if origin == 1 && (wiki_only_node(entity) || (!literal && wiki_only_node(target))) { return false; }
        if origin == 2 && starts_with(entity, "Page:") && predicate == "revision" {
            if !literal { return false; }
            let rev = canonical_natural(target[1..]); if rev <= 0 { return false; }
            let claim: RetrievedRevision& = ix.revisions.get_or_insert(entity[5..], RetrievedRevision {});
            if claim.metadata != 0 && claim.metadata != rev { claim.conflict = true; }
            claim.metadata = rev;
        }
        let id = s.records.len as i32;
        if !s.counts.record(s.records, s.occurrences, row) {
            let existing = s.counts.rows.get(row); guard existing else { return false; }
            ix.origins[existing] |= origin;
            continue;
        }
        ix.origins.push(origin); ix.literal_next.push(-1);
        let src = s.intern(entity);
        if literal {
            ix.literal_head.resize(s.names.len, -1);
            ix.literal_next[id] = ix.literal_head[src]; ix.literal_head[src] = id;
            if predicate == "name" || predicate == "title" || predicate == "label" {
                ix.aliases.push(Alias { src, target[1..] });
            }
        } else {
            let dst = s.intern(target);
            s.graph.add(src, dst, id);
        }
    }
    ix.literal_head.resize(s.names.len, -1);
    return true;
}

fn observe_revision(revisions: dictionary<const u8[:], RetrievedRevision>&, page: u8[:], rev: i64, metadata: bool) {
    let claim: RetrievedRevision& = revisions.get_or_insert(page, RetrievedRevision {});
    if (claim.observed != 0 && claim.observed != rev) || (claim.metadata != 0 && claim.metadata != rev) { claim.conflict = true; }
    claim.observed = rev;
    if metadata { claim.witnessed = true; }
}

// A citation must refer to an exact wiki fact with a positive revision and
// source line (zero only for exact page-revision metadata). Retain the first
// two distinct direct claims, first candidate and first unresolved claim per
// triple. Validate all witnesses, including those omitted from the output.
fn scan_evidence(ix: Retrieval&, s: profiling::Snapshot&, input: u8[:]) -> bool {
    ix.citation_of.resize(s.records.len, -1);
    var tail: const u8[:] = input;
    var rows = 0;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        if row.len == 0 { continue; }
        if rows == 0 && row == evidence_header { rows++; continue; }
        rows++;
        if row.len > max_row_bytes || rows > max_fact_rows { return false; }
        let fields = split(row, '\t');
        if fields.len != 7 || !clean_field(fields[3]) || trim(fields[3]) != fields[3] || fields[3].len > 1024 { return false; }
        let rev = canonical_natural(fields[4]); let line = canonical_natural(fields[5]);
        if rev <= 0 || line < 0 { return false; }
        let metadata = starts_with(fields[0], "Page:") && fields[1] == "revision";
        if (metadata || line == 0) && (!metadata || line != 0 || fields[0] != str("Page:", fields[3]) ||
            fields[2] != str("=", fields[4]) || fields[6] != "direct") { return false; }
        let size = fields[0].len + fields[1].len + fields[2].len + 2;
        let found = s.counts.rows.get(row[..size]); guard found else { return false; }
        if (ix.origins[found] & 2) == 0 { return false; }
        let citation = row[size+1..];
        var id = ix.citation_of[found];
        if id < 0 {
            id = ix.citations.len as i32;
            ix.citation_of[found] = id; ix.citations.push(Citations {});
        }
        let slots = &ix.citations[id];
        let next = ix.evidence.len as i32;
        if fields[6] == "direct" {
            if slots.direct < 0 { slots.direct = next; }
            else if slots.second < 0 && citation != ix.evidence[slots.direct] { slots.second = next; }
            else {
                if citation != ix.evidence[slots.direct] && (slots.second < 0 || citation != ix.evidence[slots.second]) { slots.omitted = true; }
                continue;
            }
        } else if fields[6] == "candidate" {
            if slots.candidate >= 0 { if citation != ix.evidence[slots.candidate] { slots.omitted = true; } continue; }
            slots.candidate = next;
        } else if fields[6] == "unresolved" {
            if slots.unresolved >= 0 { if citation != ix.evidence[slots.unresolved] { slots.omitted = true; } continue; }
            slots.unresolved = next;
        } else { return false; }
        ix.evidence.push(citation);
    }
    return true;
}

// Observe the complete validated evidence stream before deriving any
// certainty. Keep this pass separate from citation-table growth.
fn observe_evidence(revisions: dictionary<const u8[:], RetrievedRevision>&, input: u8[:]) {
    var tail: const u8[:] = input;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        if row.len == 0 || row == evidence_header { continue; }
        let fields = split(row, '\t');
        observe_revision(revisions, fields[3], canonical_natural(fields[4]), fields[5] == "0");
    }
}

// Claim fields are retained verbatim; derived confidence uses the weakest
// witness on the triple, even one omitted by the citation display cap.
fn review_citations(ix: Retrieval&, s: profiling::Snapshot&, input: u8[:]) {
    var tail: const u8[:] = input;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        if row.len == 0 || row == evidence_header { continue; }
        let fields = split(row, '\t');
        let size = fields[0].len + fields[1].len + fields[2].len + 2;
        let found = s.counts.rows.get(row[..size]); guard found else { abort("validated citation lost"); }
        let id = ix.citation_of[found]; if id < 0 { abort("validated citation lost"); }
        let slots = &ix.citations[id];
        let status = retrieved_revision(ix, fields[3]);
        slots.revision_status = max(slots.revision_status, status);
        let claim: u8 = if fields[6] == "direct" { 0 } else if fields[6] == "candidate" { 1 } else { 2 };
        let wrong_origin = starts_with(fields[0], "Page:") && fields[0][5..] != fields[3];
        let derived: u8 = if status >= 2 { 2 } else if status == 1 || wrong_origin { max(claim, 1) } else { claim };
        slots.confidence = max(slots.confidence, derived);
    }
}

fn token_byte(c: u8) -> bool {
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c >= 128 || c == '_';
}
fn stop_word(word: u8[:]) -> bool {
    for skip in ["a", "an", "the", "of", "to", "in", "on", "and", "or", "for", "is", "are", "was", "how", "what", "why", "where", "when", "which", "do", "does", "can", "could", "i", "me", "my", "find", "show", "get", "about"] {
        if word == skip { return true; }
    }
    return false;
}
fn query_words(query: u8[:], words: const u8[:][>..]&) -> bool {
    var start = 0;
    for i in query.len + 1 {
        if i < query.len && token_byte(query[i]) { continue; }
        let word = query[start..i]; start = i+1;
        if word.len < 2 || stop_word(word) || contains(words, word) { continue; }
        if word.len > 128 || words.len == 8 { return false; }
        words.push(word);
    }
    return words.len > 0;
}
fn lexical_score(text: u8[:], query: u8[:], words: const u8[:][:]) -> i32 {
    if text.len == 0 || text.len > 1024 { return 0; }
    var lower = str(text); to_lower(lower);
    if lower == query || (words.len == 1 && lower == words[0]) { return 1000; }
    var score: i32 = 0; var matches = 0;
    for word in words {
        var start = 0; var matched = false; var whole = false;
        while start < lower.len {
            let relative = find(lower[start..], word);
            if relative < 0 { break; }
            let at = start + relative; let end = at + word.len;
            if (at == 0 || !token_byte(lower[at-1])) && (end == lower.len || !token_byte(lower[end])) {
                whole = true; break;
            }
            matched = true; start = at+1;
        }
        if whole || (matched && word.len >= 3) { matches++; score += if whole { 60 } else { 50 }; }
    }
    if matches == words.len { score += 30; }
    return score;
}

struct Visit { node: i32, seed: i32, depth: i32 }
struct RetrievalHit { fact: i32, seed: i32, distance: i32, origin: u8, citation: i32 = -1 }
fn retrieve(game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], query: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if limit <= 0 || limit > 1000 || query.len > 256 || !clean_field(query) ||
        game_facts.len + wiki_facts.len > max_fact_bytes || evidence.len > max_fact_bytes ||
        !source::valid_utf8(query) || !source::valid_utf8(game_facts) ||
        !source::valid_utf8(wiki_facts) || !source::valid_utf8(evidence) { return false; }
    let text = trim(query); if text.len == 0 { return false; }
    var lower = str(text); to_lower(lower);
    var words: const u8[:][>..] = [];
    let typed = entity_id(text);
    if !typed && !query_words(lower, words) { return false; }

    var graph = profiling::Graph {};
    var snapshot = profiling::Snapshot { graph };
    var ix = Retrieval {};
    graph.table(0); graph.relation(0, 0, 0);
    if !scan_facts(ix, snapshot, game_facts, 1) || !scan_facts(ix, snapshot, wiki_facts, 2) ||
        snapshot.names.len == 0 || !graph.valid() || !scan_evidence(ix, snapshot, evidence) { return false; }
    observe_evidence(ix.revisions, evidence);
    review_citations(ix, snapshot, evidence);

    var seeds: i32[>..] = [];
    var match_count = 0;
    var truncated = false;
    var match_kind: const u8[:] = "exact_id";
    if typed {
        let id = snapshot.nodes.get(text);
        if id { seeds.push(id); match_count = 1; }
    } else {
        var scores: i32[>..] = []; scores.resize(snapshot.names.len, 0);
        for name, i in snapshot.names {
            let kind, label, ok = split_once(name, ':');
            if label.len > 1024 { truncated = true; }
            scores[i] = lexical_score(label, lower, words);
        }
        for alias in ix.aliases {
            if alias.text.len > 1024 { truncated = true; }
            scores[alias.node] = max(scores[alias.node], lexical_score(alias.text, lower, words));
        }
        var best: i32 = 0; for score in scores { best = max(best, score); }
        match_kind = if best == 1000 { "exact_label" } else { "lexical" };
        if best > 0 {
            // Keep only the best relevance tier; ties are visible through
            // match_count, sorted by complete typed identity, capped at 8.
            for score, i in scores {
                if score != best { continue; }
                match_count++;
                seeds.push(i as i32);
                sort(seeds) { a, b => compare(snapshot.names[a], snapshot.names[b]) < 0 };
                if seeds.len > min(max_seeds, limit) { seeds.pop(); }
            }
        }
    }
    out.append(retrieval_header);
    if seeds.len == 0 { return true; }
    if match_count > seeds.len { truncated = true; }

    var visited: bool[>..] = []; visited.resize(snapshot.names.len, false);
    var emitted: bool[>..] = []; emitted.resize(snapshot.records.len, false);
    var queue: Visit[>..] = [];
    for seed in seeds { queue.push(Visit { seed, seed, 0 }); visited[seed] = true; }
    var hits: RetrievalHit[>..] = [];
    fn emit_row(id: i32, v: Visit, distance: i32, origin: u8, citation: i32 = -1) {
        if hits.len >= limit { truncated = true; return; }
        hits.push(RetrievalHit { id, v.seed, distance, origin, citation });
    }
    fn emit(id: i32, v: Visit, distance: i32) {
        if emitted[id] { return; }
        if hits.len >= limit { truncated = true; return; }
        emitted[id] = true;
        let origins = ix.origins[id];
        if (origins & 1) != 0 { emit_row(id, v, distance, 1); }
        if (origins & 2) == 0 { return; }
        let cite_id = ix.citation_of[id];
        if cite_id < 0 { emit_row(id, v, distance, 2); return; }
        let citations = &ix.citations[cite_id];
        if citations.omitted { truncated = true; }
        for cite in [citations.direct, citations.second, citations.candidate, citations.unresolved] {
            if cite >= 0 { emit_row(id, v, distance, 2, cite); }
        }
    }
    var at = 0;
    while at < queue.len && at < max_visits && hits.len < limit {
        let v = queue[at]; at++;
        let head = graph.heads[v.node];
        var literal = ix.literal_head[v.node];
        var outgoing = head.outgoing;
        var incoming = head.incoming;
        // Interleave both directions and literals to prevent a hub from
        // swamping one direction. Visits remain breadth-first (two hops).
        for i in max_links {
            if hits.len >= limit { truncated = true; break; }
            if literal >= 0 && i < max_literals { emit(literal, v, v.depth); literal = ix.literal_next[literal]; }
            for reverse in [false, true] {
                let edge = if reverse { incoming } else { outgoing };
                if edge < 0 { continue; }
                let e = graph.edges[edge]; let neighbor = if reverse { e.src } else { e.dst };
                emit(e.element, v, v.depth + 1);
                if !visited[neighbor] {
                    if v.depth == 0 && queue.len < max_visits && hits.len < limit {
                        visited[neighbor] = true; queue.push(Visit { neighbor, v.seed, 1 });
                    } else { truncated = true; }
                }
                if reverse { incoming = e.prev; } else { outgoing = e.next; }
            }
            if outgoing < 0 && incoming < 0 && (literal < 0 || i >= max_literals-1) { break; }
        }
        if outgoing >= 0 || incoming >= 0 || literal >= 0 { truncated = true; }
    }
    if at < queue.len { truncated = true; }
    let coverage = if truncated { "truncated" } else { "within_bounds" };
    for hit, i in hits {
        let origin = if hit.origin == 1 { "game" } else { "wiki" };
        let citation = if hit.citation >= 0 { ix.evidence[hit.citation] }
            else if hit.origin == 1 { "\t\t\tgame_fact" } else { "\t\t\tunresolved" };
        let cite_id = ix.citation_of[hit.fact];
        var confidence: const u8[:] = "unresolved"; var revision_status: const u8[:] = "missing";
        if hit.origin == 1 { confidence = "game_fact"; revision_status = "not_applicable"; }
        else if cite_id >= 0 {
            let witnesses = ix.citations[cite_id];
            confidence = confidence_labels[witnesses.confidence]; revision_status = revision_labels[witnesses.revision_status];
        }
        format(out, i+1, "\t", hit.distance, "\t", snapshot.names[hit.seed], "\t", match_kind, "\t", match_count, "\t",
            snapshot.records[hit.fact], "\t", origin, "\t", citation, "\t", confidence, "\t", revision_status, "\t", coverage, "\n");
    }
    return true;
}
