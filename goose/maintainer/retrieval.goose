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
const max_hops = 6;
const max_queries = 100;
const max_batch_rows = 10000;
const retrieval_header = "rank\tdistance\tmatched_entity\tmatch_kind\tmatch_count\tsource\tpredicate\ttarget\torigin\tpage\trevision\tline\tclaim_confidence\tconfidence\trevision_status\tcoverage\n";
const evidence_header = "source\trelation\ttarget\tpage\trevision\tline\tconfidence";

enum RetrievalIntent { Default, Schema, Code, Game, Acquisition, Style, Usage, Links }
enum EdgeRole { Generic, Other, GameData, GameBridge, Identity, Code, Schema, SchemaAnchor, Style, StyleAnchor }

fn retrieval_intent(word: u8[:]) -> RetrievalIntent {
    if contains(["cargo", "schema", "field", "fields", "table", "tables", "query", "queries"], word) { return RetrievalIntent.Schema; }
    if contains(["code", "template", "module", "lua", "parameter", "parameters", "function", "functions", "transclusion", "invoke", "invokes"], word) { return RetrievalIntent.Code; }
    if contains(["game", "skill", "gem", "stat", "modifier", "mechanic"], word) { return RetrievalIntent.Game; }
    if contains(["acquisition", "identity", "recipe", "drop", "obtain", "grants"], word) { return RetrievalIntent.Acquisition; }
    if contains(["style", "css", "skin", "selector", "styles"], word) { return RetrievalIntent.Style; }
    if contains(["usage", "caller", "callers", "dependents", "references", "calls", "use", "uses", "used"], word) { return RetrievalIntent.Usage; }
    if contains(["links", "link", "navigation"], word) { return RetrievalIntent.Links; }
    return RetrievalIntent.Default;
}
fn intent_specificity(intent: RetrievalIntent) -> i32 {
    if intent == RetrievalIntent.Default { return 0; }
    if intent == RetrievalIntent.Usage || intent == RetrievalIntent.Links { return 1; }
    if intent == RetrievalIntent.Game || intent == RetrievalIntent.Code { return 2; }
    return 3;
}
fn intent_band(intent: RetrievalIntent, role: EdgeRole) -> i32 {
    if intent == RetrievalIntent.Schema {
        return if role == EdgeRole.SchemaAnchor { 2 } else if role == EdgeRole.Schema || role == EdgeRole.Code || role == EdgeRole.Identity { 1 } else { 0 };
    }
    if intent == RetrievalIntent.Code {
        return if role == EdgeRole.Code { 2 } else if role == EdgeRole.Schema || role == EdgeRole.SchemaAnchor || role == EdgeRole.Identity || role == EdgeRole.Style || role == EdgeRole.StyleAnchor { 1 } else { 0 };
    }
    if intent == RetrievalIntent.Style {
        return if role == EdgeRole.StyleAnchor { 2 } else if role == EdgeRole.Style || role == EdgeRole.Code || role == EdgeRole.Identity { 1 } else { 0 };
    }
    if intent == RetrievalIntent.Game || intent == RetrievalIntent.Acquisition {
        if role == EdgeRole.GameBridge || role == EdgeRole.Identity || (role == EdgeRole.GameData && intent == RetrievalIntent.Game) { return 2; }
        return if intent == RetrievalIntent.Game && (role == EdgeRole.Code || role == EdgeRole.Schema || role == EdgeRole.SchemaAnchor) { 1 } else { 0 };
    }
    if intent == RetrievalIntent.Links { return if role == EdgeRole.Generic { 2 } else { 1 }; }
    if role == EdgeRole.Generic { return 0; }
    if role == EdgeRole.GameData || role == EdgeRole.Other || role == EdgeRole.Style { return 1; }
    return 2;
}
fn edge_role(origin: u8, src: u8[:], predicate: u8[:]) -> EdgeRole {
    if origin == 1 {
        if contains(["variant", "grants", "reward", "ingredient", "ingredients", "recipe", "implicit", "uses", "additional effect", "minion command", "spectre"], predicate) ||
            (predicate == "primary" && starts_with(src, "Gem:")) { return EdgeRole.GameBridge; }
        return EdgeRole.GameData;
    }
    if predicate == "game identity" || predicate == "redirects" { return EdgeRole.Identity; }
    if starts_with(predicate, "game dependency ") {
        let field = predicate["game dependency ".len..];
        if contains(["metadata_id", "base_item_id", "skill_id", "gem_effect_id", "id"], field) { return EdgeRole.Identity; }
        return if ends_with(field, "_id") && (starts_with(field, "stat") || starts_with(field, "static_stat") ||
            starts_with(field, "quality_type") || starts_with(field, "progression")) { EdgeRole.GameData } else { EdgeRole.GameBridge };
    }
    if contains(["transcludes", "invokes", "requires", "loads_data", "loads_json_data", "passes parameter", "uses parameter",
        "calls function", "aliases", "defines_function", "uses_function"], predicate) || starts_with(predicate, "passes function argument:") { return EdgeRole.Code; }
    if predicate == "declared_by" {
        if starts_with(src, "TemplateParam:") || starts_with(src, "LuaFunction:") { return EdgeRole.Code; }
        if starts_with(src, "CSSClass:") || starts_with(src, "CSSId:") || starts_with(src, "ResourceLoader:") { return EdgeRole.StyleAnchor; }
        return EdgeRole.SchemaAnchor;
    }
    if contains(["queries", "stores", "attaches", "in_table", "populated_by"], predicate) { return EdgeRole.SchemaAnchor; }
    if contains(["reads_field", "writes_field"], predicate) { return EdgeRole.Schema; }
    if contains(["defines_class", "defines_id", "styled_by"], predicate) { return EdgeRole.StyleAnchor; }
    if contains(["uses_class", "uses_id", "loads_module"], predicate) { return EdgeRole.Style; }
    if contains(["links", "link", "categorizes", "category", "embeds", "external", "references"], predicate) { return EdgeRole.Generic; }
    return EdgeRole.Other;
}

fn warning_literal(role: u8[:]) -> bool {
    return role == "unresolved" || role == "game identity unresolved" || ends_with(role, "_unresolved");
}
fn warning_relevant(role: u8[:], intent: RetrievalIntent) -> bool {
    if intent == RetrievalIntent.Default || role == "unresolved" { return true; }
    if starts_with(role, "cargo_") { return intent == RetrievalIntent.Schema; }
    if role == "game identity unresolved" { return intent == RetrievalIntent.Game || intent == RetrievalIntent.Acquisition; }
    if starts_with(role, "css_") || starts_with(role, "selector_") { return intent == RetrievalIntent.Style; }
    return intent == RetrievalIntent.Code;
}
fn experimental_page(name: u8[:]) -> bool {
    return starts_with(name, "Page:") && (ends_with(name, "/sandbox") || ends_with(name, "/testcases"));
}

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
    literal_head: profiling::Heads[>..] = [], literal_next: i32[>..] = [],
    edge_roles: EdgeRole[>..] = [], degree: i32[>..] = [],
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
    for kind in ["Page:", "CargoTable:", "CargoField:", "CSSClass:", "CSSId:", "ResourceLoader:", "TemplateParam:", "LuaFunction:", "Article:"] {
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
fn scan_facts(ix: Retrieval&, s: profiling::Snapshot&, input: u8[:], origin: u8, cited:bool=false, byte_limit:i64=max_fact_bytes) -> bool {
    var tail: const u8[:] = input;
    var bytes=0; var first=true;
    while tail.len > 0 {
        let raw, rest, more = split_once(tail, '\n'); tail = rest;
        if raw.len == 0 { continue; }
        if cited && first && raw==evidence_header { first=false; continue; }
        first=false;
        let entity, suffix, ok = split_once(raw,'\t');
        let predicate, after, valid = split_once(suffix,'\t');
        if !ok || !valid { return false; }
        var target:const u8[:]=after;
        if cited {
            let value,citation,found=split_once(after,'\t'); if !found { return false; } target=value;
        }
        let row=if cited {raw[..entity.len+predicate.len+target.len+2]}else{raw};
        if cited { bytes+=row.len+1; if bytes>byte_limit { return false; } }
        ix.input_rows++;
        if raw.len > max_row_bytes || ix.input_rows > max_fact_rows { return false; }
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
            ix.literal_head.resize(s.names.len, profiling::Heads {});
            let important = warning_literal(predicate) || contains(["name", "title", "label", "revision", "parameter", "parameter declaration"], predicate);
            let head: i32& = if important { ix.literal_head[src].outgoing } else { ix.literal_head[src].incoming };
            ix.literal_next[id] = head; head = id;
            if predicate == "name" || predicate == "title" || predicate == "label" {
                ix.aliases.push(Alias { src, target[1..] });
            }
        } else {
            let dst = s.intern(target);
            s.graph.add(src, dst, id);
            ix.edge_roles.push(edge_role(origin, entity, predicate));
        }
    }
    ix.literal_head.resize(s.names.len, profiling::Heads {});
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
    for skip in ["a", "an", "the", "of", "to", "in", "on", "and", "or", "for", "is", "are", "was", "how", "what", "why", "where", "when", "which", "do", "does", "can", "could", "i", "me", "my", "who", "by", "from", "with", "that", "this", "its", "has", "have", "find", "show", "get", "about"] {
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

fn seed_intent(s: profiling::Snapshot&, roles: EdgeRole[:], seed: i32) -> RetrievalIntent {
    let name = s.names[seed];
    if starts_with(name, "CSSClass:") || starts_with(name, "CSSId:") || starts_with(name, "ResourceLoader:") ||
        (starts_with(name, "Page:MediaWiki:") && ends_with(name, ".css")) { return RetrievalIntent.Style; }
    if starts_with(name, "CargoTable:") || starts_with(name, "CargoField:") { return RetrievalIntent.Schema; }
    if starts_with(name, "LuaFunction:") || starts_with(name, "TemplateParam:") || starts_with(name, "Page:Module:") { return RetrievalIntent.Code; }
    // A template's exact ID alone may mean implementation or callers. Keep
    // both directions in the default; recognize concrete schema-query roles
    // in a bounded sample rather than guessing from the template title.
    if starts_with(name, "Page:Template:") {
        var cursor = s.graph.heads[seed].outgoing;
        for i in 32 {
            if cursor < 0 { break; }
            if roles[cursor] == EdgeRole.Schema || roles[cursor] == EdgeRole.SchemaAnchor { return RetrievalIntent.Schema; }
            cursor = s.graph.edges[cursor].next;
        }
    }
    return RetrievalIntent.Default;
}

struct FrontierFact { fact: i32, neighbor: i32, seed: i32, distance: i32, cost: i32, order: i32, expand: bool }
struct RetrievalHit { fact: i32, seed: i32, distance: i32, origin: u8, citation: i32 = -1 }
fn route_cost(role: EdgeRole, intent: RetrievalIntent, reverse: bool, degree: i32) -> i32 {
    let band = intent_band(intent, role);
    var cost: i32 = if band == 2 { 1 } else if band == 1 { if intent == RetrievalIntent.Default { 4 } else { 2 } } else { 16 };
    if intent == RetrievalIntent.Usage { if !reverse { cost += 2; } }
    else if intent == RetrievalIntent.Code && reverse && role == EdgeRole.Code { cost += 2; }
    if role == EdgeRole.GameData { cost += 3; }
    if !reverse && role == EdgeRole.Identity &&
        (intent == RetrievalIntent.Schema || intent == RetrievalIntent.Code || intent == RetrievalIntent.Style) { cost += 8; }
    // A dense mechanic or generic link target is usually a poor route. An
    // item/template/schema identity is still useful even when shared widely.
    if role == EdgeRole.GameData || role == EdgeRole.Generic || role == EdgeRole.Other {
        if degree > 64 { cost += 5; } else if degree > 16 { cost++; }
    }
    return cost;
}
fn route_expands(role: EdgeRole, intent: RetrievalIntent, depth: i32, degree: i32) -> bool {
    if depth >= max_hops { return false; }
    if role == EdgeRole.Generic { return intent == RetrievalIntent.Links && depth < 2; }
    if role == EdgeRole.GameData || role == EdgeRole.Other { return depth < 2 && degree <= 64 && intent != RetrievalIntent.Acquisition; }
    return true;
}
// A batch builds one read-only index over borrowed, validated input bytes.
// Query parsing and every traversal/output buffer are scoped per request.
struct RetrievalQuery { query: const u8[:], limit: i64 }
fn load_retrieval(snapshot: profiling::Snapshot&, ix: Retrieval&, game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], cited_only:bool=false) -> bool {
    if (cited_only && (wiki_facts.len>0 || (evidence.len>0 && !ends_with(evidence,"\n")))) || game_facts.len + wiki_facts.len > max_fact_bytes || evidence.len > max_fact_bytes ||
        !source::valid_utf8(game_facts) || !source::valid_utf8(wiki_facts) || !source::valid_utf8(evidence) { return false; }
    let graph = snapshot.graph;
    graph.table(0); graph.relation(0, 0, 0);
    if !scan_facts(ix, snapshot, game_facts, 1) || !scan_facts(ix, snapshot, if cited_only {evidence}else{wiki_facts}, 2,cited_only,max_fact_bytes-game_facts.len) ||
        snapshot.names.len == 0 || !graph.valid() || !scan_evidence(ix, snapshot, evidence) { return false; }
    observe_evidence(ix.revisions, evidence);
    review_citations(ix, snapshot, evidence);
    ix.degree.resize(snapshot.names.len, 0);
    for e in graph.edges { ix.degree[e.src]++; ix.degree[e.dst]++; }
    return true;
}
fn valid_request(query: u8[:], limit: i64) -> bool {
    return limit > 0 && limit <= 1000 && query.len <= 256 && clean_field(query) && source::valid_utf8(query);
}
fn query_retrieval(snapshot: profiling::Snapshot&, ix: Retrieval&, query: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if !valid_request(query, limit) { return false; }
    let graph = snapshot.graph;
    let anchor, raw_intent, explicit = split_once(trim(query), " | ");
    let text = trim(anchor); if text.len == 0 { return false; }
    var lower = str(text); to_lower(lower);
    var words: const u8[:][>..] = [];
    let typed = entity_id(text);
    var intent = RetrievalIntent.Default;
    if explicit {
        var option = str(trim(raw_intent)); to_lower(option); intent = retrieval_intent(option);
        if intent == RetrievalIntent.Default { return false; }
    }
    if !typed {
        if !query_words(lower, words) { return false; }
        var content: const u8[:][>..] = [];
        for word in words {
            let option = retrieval_intent(word);
            if option == RetrievalIntent.Default { content.push(word); }
            else if !explicit && intent_specificity(option) > intent_specificity(intent) { intent = option; }
        }
        // Keep the full exact label first; intent words refine fuzzy anchors
        // only if another meaningful term remains.
        if content.len > 0 { words.clear(); words.append(content); }
    }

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
    if intent == RetrievalIntent.Default && seeds.len == 1 { intent = seed_intent(snapshot, ix.edge_roles, seeds[0]); }

    var visited: bool[>..] = []; visited.resize(snapshot.names.len, false);
    var emitted: bool[>..] = []; emitted.resize(snapshot.records.len, false);
    var frontier: FrontierFact[>..<] = [];
    var hits: RetrievalHit[>..] = [];
    var visits = 0;
    fn less(a: FrontierFact, b: FrontierFact) -> bool {
        if a.cost != b.cost { return a.cost < b.cost; }
        if a.distance != b.distance { return a.distance < b.distance; }
        if a.order != b.order { return a.order < b.order; }
        let edge = compare(snapshot.records[a.fact], snapshot.records[b.fact]);
        return if edge != 0 { edge < 0 } else { compare(snapshot.names[a.seed], snapshot.names[b.seed]) < 0 };
    }
    fn push(candidate: FrontierFact) {
        heap_push(frontier, candidate) { a, b => less(a, b) };
    }
    fn schedule(node: i32, seed: i32, depth: i32, cost: i32) {
        visited[node] = true; visits++;
        // Original adjacency already runs in descending insertion order.
        // Select the same prefix of each intent band, at visited nodes only;
        // no query can mutate the shared graph or partition unrelated edges.
        var selected: i32[..16][6] = [[], [], [], [], [], []];
        for reverse in [false, true] {
            var cursor = if reverse { graph.heads[node].incoming } else { graph.heads[node].outgoing };
            let direction = if reverse { 1 } else { 0 };
            while cursor >= 0 {
                let e = graph.edges[cursor]; let band = intent_band(intent, ix.edge_roles[cursor]);
                let cap = if band == 0 && intent != RetrievalIntent.Links { 4 } else { max_links };
                let bucket = &selected[band*2+direction];
                if bucket.len < cap { bucket.push(cursor); } else { truncated = true; }
                cursor = if reverse { e.prev } else { e.next };
            }
        }
        for band in 3 {
            for reverse in [false, true] {
                let direction = if reverse { 1 } else { 0 };
                for cursor, i in selected[band*2+direction] {
                    let e = graph.edges[cursor]; let role = ix.edge_roles[cursor];
                    let neighbor = if reverse { e.src } else { e.dst };
                    let degree = ix.degree[neighbor];
                    if !emitted[e.element] {
                        var next_cost = cost + route_cost(role, intent, reverse, degree);
                        // Test/sandbox branches are real static references;
                        // rank ordinary dependencies first outside such a root.
                        let order = i as i32 + (if role == EdgeRole.Code && experimental_page(snapshot.names[neighbor]) && !experimental_page(snapshot.names[seed]) { max_links as i32 } else { 0 });
                        // A shared owner may have hundreds of unrelated members.
                        // Enter it normally, but prefer a seed's direct usage
                        // over traversing every member of that common hub.
                        if depth > 0 && reverse && ix.degree[node] > 64 &&
                            (role == EdgeRole.StyleAnchor || role == EdgeRole.SchemaAnchor) { next_cost += 6; }
                        // Confidence affects proof, not topology. Ambiguous
                        // edges remain retrievable and never gain certainty.
                        push(FrontierFact { e.element, neighbor, seed, depth+1, next_cost, order,
                            route_expands(role, intent, depth+1, degree) });
                    }
                }
            }
        }
        let literals = ix.literal_head[node];
        var warnings: const u8[:][..16] = [];
        for important in [true, false] {
            var cursor = if important { literals.outgoing } else { literals.incoming };
            for i in max_literals {
                if cursor < 0 { break; }
                let row = snapshot.records[cursor]; let src, rest, ok = split_once(row, '\t');
                let role, value, valid = split_once(rest, '\t');
                let warning = warning_literal(role);
                // Retain a representative of every unresolved relation early;
                // repeated diagnostics do not consume the whole path budget.
                let repeated_warning = warning && contains(warnings, role);
                if warning && !repeated_warning { warnings.push(role); }
                let priority: i32 = if warning { if repeated_warning || !warning_relevant(role, intent) { 8 } else { 1 } }
                    else if intent == RetrievalIntent.Default && depth == 0 && important && role != "revision" { 2 }
                    else if intent == RetrievalIntent.Game && depth == 0 && role != "revision" { 3 }
                    else if important { 9 } else { 14 };
                if !emitted[cursor] { push(FrontierFact { cursor, -1, seed, depth, cost+priority, i as i32, false }); }
                cursor = ix.literal_next[cursor];
            }
            if cursor >= 0 { truncated = true; }
        }
    }
    fn emit_row(fact: i32, seed: i32, distance: i32, origin: u8, citation: i32 = -1) {
        if hits.len >= limit { truncated = true; return; }
        hits.push(RetrievalHit { fact, seed, distance, origin, citation });
    }
    // Reserve the first witness for every selected path edge before spending
    // remaining rows on repeated citations. No deeper edge can be reached
    // before every edge connecting it to its matched seed has been emitted.
    fn first_witness(candidate: FrontierFact) {
        let fact = candidate.fact; let origins = ix.origins[fact];
        if (origins & 1) != 0 { emit_row(fact, candidate.seed, candidate.distance, 1); return; }
        let cite_id = ix.citation_of[fact];
        if cite_id < 0 { emit_row(fact, candidate.seed, candidate.distance, 2); return; }
        let citations = ix.citations[cite_id];
        if citations.omitted { truncated = true; }
        let witness = if citations.direct >= 0 { citations.direct } else if citations.candidate >= 0 { citations.candidate } else { citations.unresolved };
        emit_row(fact, candidate.seed, candidate.distance, 2, witness);
    }
    for seed in seeds { schedule(seed, seed, 0, 0); }
    while frontier.len > 0 && hits.len < limit {
        let candidate = frontier[0];
        heap_pop(frontier) { a, b => less(a, b) };
        if emitted[candidate.fact] { continue; }
        emitted[candidate.fact] = true; first_witness(candidate);
        if candidate.neighbor >= 0 && !visited[candidate.neighbor] {
            if candidate.expand && visits < max_visits && hits.len < limit {
                schedule(candidate.neighbor, candidate.seed, candidate.distance, candidate.cost);
            } else { truncated = true; }
        }
    }
    if frontier.len > 0 { truncated = true; }
    let primary_count = hits.len;
    for i in primary_count {
        let hit = hits[i]; let origins = ix.origins[hit.fact];
        if (origins & 2) == 0 { continue; }
        let cite_id = ix.citation_of[hit.fact];
        if cite_id < 0 {
            if hit.origin == 1 { emit_row(hit.fact, hit.seed, hit.distance, 2); }
            continue;
        }
        let citations = ix.citations[cite_id];
        if citations.omitted { truncated = true; }
        for cite in [citations.direct, citations.second, citations.candidate, citations.unresolved] {
            if cite >= 0 && cite != hit.citation { emit_row(hit.fact, hit.seed, hit.distance, 2, cite); }
        }
    }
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

fn retrieve(game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], query: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if !valid_request(query, limit) { return false; }
    var graph = profiling::Graph {};
    var snapshot = profiling::Snapshot { graph };
    var ix = Retrieval {};
    return load_retrieval(snapshot, ix, game_facts, wiki_facts, evidence) && query_retrieval(snapshot, ix, query, limit, out);
}

// False means invalid batch size or shared corpus (no callbacks). A malformed
// individual request reports false and an empty result, then the batch proceeds.
// The result slice is borrowed for this callback only; copy it to retain it.
fn retrieve_many<F>(game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], queries: RetrievalQuery[:], cited_only:bool=false) -> bool {
    if queries.len == 0 || queries.len > max_queries { return false; }
    var rows = 0;
    for request in queries {
        if request.limit > 0 && request.limit <= 1000 { rows += request.limit; }
    }
    if rows > max_batch_rows { return false; }
    var graph = profiling::Graph {};
    var snapshot = profiling::Snapshot { graph };
    var ix = Retrieval {};
    if !load_retrieval(snapshot, ix, game_facts, wiki_facts, evidence,cited_only) { return false; }
    var result: u8[>..] = [];
    for request, i in queries {
        result.clear();
        let ok = query_retrieval(snapshot, ix, request.query, request.limit, result);
        F(i, ok, result[..]);
    }
    return true;
}


// Cited-only mode derives each fact row directly as a borrowed exact prefix
// of its seven-column witness. It never asserts coverage of uncited facts.
fn retrieve_cited(game_facts:u8[:],evidence:u8[:],query:u8[:],limit:i64,out:u8[>..]&)->bool {
    if !valid_request(query,limit) { return false; }
    var graph=profiling::Graph {}; var snapshot=profiling::Snapshot {graph}; var ix=Retrieval {};
    return load_retrieval(snapshot,ix,game_facts,"",evidence,true) && query_retrieval(snapshot,ix,query,limit,out);
}
