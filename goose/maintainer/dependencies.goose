namespace maintainer;
import std;
import dictionary;
import json;
import source;
import profiling;

// A source-bound, directed acquisition frontier. The existing lexical
// scanners produce the only dependency observations; no name search, parser
// execution, guessed Cargo owner, or caller-wide/namespace crawl is involved.
const dependency_max_pages = 10000;
const dependency_max_queries = 32;
const dependency_max_frontier = 100;
const dependency_max_visits = 512;
const dependency_max_fanout = 32;
const dependency_max_depth = 6;
const dependency_max_bytes = 16 * 1024 * 1024;
struct DependencyQuery { entity: const u8[:], intent: const u8[:], first_line: i64 = 0, last_line: i64 = 0, revision: i64 = 0, content_sha256: const u8[:] = "" }
enum DependencyPageState { Extracted, Opaque, Failed }
struct DependencyPage { entity: const u8[:], model: const u8[:], ns: i32, id: i64, revision: i64, latest: i64, digest: u8[32], source_sha: const u8[:], state: DependencyPageState, lines: i32 }
struct DependencyEdge { src: const u8[:], role: const u8[:], target: const u8[:], owner: i32, line: i32, kind: PlanEvidenceKind, next: i32 = -1, reverse: i32 = -1 }
root struct DependencyIndex {
    pages:      DependencyPage[>..]          = [], edges: DependencyEdge[>..] = [], arena: u8[>..] = [],
    titles:     dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    ids:        dictionary<i64, i32>         = dictionary<i64, i32> {}, revisions: dictionary<i64, bool> = dictionary<i64, bool> {},
    heads:      dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    identities: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {}, failed: bool = false,
}
fn dependency_namespace(title: u8[:]) -> i64 {
    if wiki_title(title) != title || !source::valid_utf8(title) { return -1; }
    for ns in [0, 8, 10, 12, 14, 274, 828, 10000, 10002, 10004, 10006, 10008, 10010, 10012, 10014, 10016, 1, 2, 3, 4, 5, 6, 7, 9, 11, 13, 15, 829] {
        if wiki_api_title(ns, title) { return ns; }
    }
    return -1;
}
fn dependency_title(entity: u8[:]) -> const u8[:] {
    if starts_with(entity, "Page:") { return entity[5..]; }
    if starts_with(entity, "TemplateParam:") || starts_with(entity, "LuaFunction:") {
        let _, tail, ok = split_once(entity, ':'); let owner, key, found = split_once(tail, '#');
        if found && key.len > 0 && (if starts_with(entity, "TemplateParam:") { starts_with(owner, "Template:") } else { starts_with(owner, "Module:") }) { return owner; }
    }
    return "";
}
fn dependency_auxiliary(title: u8[:]) -> bool {
    return title == "Template:Documentation" || ends_with(title, "/doc") || ends_with(title, "/sandbox") || ends_with(title, "/testcases");
}
fn dependency_auto_namespace(ns: i64) -> bool {
    return contains([0, 8, 10, 12, 14, 274, 828], ns) || (ns >= 10000 && ns <= 10016 && ns % 2 == 0);
}
fn dependency_edge_role(role: u8[:]) -> bool {
    return contains(["transcludes", "invokes", "requires", "loads_data", "loads_json_data", "redirects", "calls function", "passes parameter",
        "declared_by", "populated_by", "in_table", "queries", "stores", "attaches", "reads_field", "writes_field", "uses_class", "uses_id", "styled_by", "loads_module", "links", "game identity"], role) ||
        starts_with(role, "passes function argument:") || starts_with(role, "game dependency ") || warning_literal(role);
}
fn dependency_page(ix: DependencyIndex&, title: u8[:], ns: i64, pageid: i64, latest: i64, revision: i64, model: u8[:], content: u8[:], source_sha: u8[:]) -> bool {
    if ix.failed || ix.pages.len >= dependency_max_pages || ix.titles.contains(title) || ix.ids.contains(pageid) || ix.revisions.contains(revision) ||
       !source::valid_sha256(source_sha) || corpus_page_status(title, ns, pageid, latest, revision, model, content) != CorpusResult.Added { ix.failed = true; return false; }
    if ix.arena.len > max_fact_bytes - title.len - model.len - source_sha.len - 5 { ix.failed = true; return false; }
    let at = ix.arena.len; format(ix.arena, "Page:", title); let entity = ix.arena[at..];
    let ma = ix.arena.len; ix.arena.append(model); let stored_model = ix.arena[ma..]; let pa = ix.arena.len; ix.arena.append(source_sha); let pin = ix.arena[pa..];
    let owner = ix.pages.len as i32;
    var f = profiling::Facts {}; var proof = str("");
    let supported = contains(["wikitext", "Scribunto", "javascript", "css"], model);
    let state = if !supported { DependencyPageState.Opaque } else if extract_wiki_page(f, proof, title, ns, revision, model, content) { DependencyPageState.Extracted } else { DependencyPageState.Failed };
    ix.pages.push(DependencyPage { entity, stored_model, ns as i32, pageid, revision, latest, source::sha256_bytes(content), pin, state, (wiki_lines(content) + 1) as i32 });
    ix.titles.insert(entity[5..], owner); ix.ids.insert(pageid, owner); ix.revisions.insert(revision, true);
    if state != DependencyPageState.Extracted { return true; }
    var tail: const u8[:] = proof; var rows: const u8[:] = f.rows; let lines = ix.pages[owner].lines;
    while tail.len > 0 {
        let row, rest, more = split_once(tail, '\n'); tail = rest;
        let fields = split(row, '\t');
        if !more || fields.len != 7 || fields[3] != title || canonical_natural(fields[4]) != revision { ix.failed = true; return false; }
        let line = canonical_natural(fields[5]); let n = fields[0].len + fields[1].len + fields[2].len + 2;
        let fact, next, ok = split_once(rows, '\n'); rows = next;
        let src, role, dst, valid = plan_triple(fact);
        if !ok || fact != row[..n] || !valid || line < 1 || line > lines || !contains(["direct", "candidate", "unresolved"], fields[6]) { ix.failed = true; return false; }
        if !dependency_edge_role(role) { continue; }
        if ix.arena.len > max_fact_bytes - fact.len || ix.edges.len >= max_fact_rows { ix.failed = true; return false; }
        let k = if fields[6] == "direct" { PlanEvidenceKind.Direct } else if fields[6] == "candidate" { PlanEvidenceKind.Candidate } else { PlanEvidenceKind.Unresolved };
        let start = ix.arena.len; ix.arena.append(fact); let a = ix.arena[start..start + src.len]; let b = ix.arena[start + src.len + 1..start + src.len + 1 + role.len]; let c = ix.arena[start + src.len + role.len + 2..];
        let head: i32& = ix.heads.get_or_insert(a, -1); let id = ix.edges.len as i32;
        var edge = DependencyEdge { a, b, c, owner, line as i32, k, head }; head = id;
        if role == "game identity" && k == PlanEvidenceKind.Direct && a == entity && dst[0] != '=' {
            let reverse: i32& = ix.identities.get_or_insert(c, -1); edge.reverse = reverse; reverse = id;
        }
        ix.edges.push(edge);
    }
    if rows.len > 0 { ix.failed = true; return false; }
    return true;
}

struct DependencyVisit { entity: const u8[:], seed: i32, depth: i32, edge: i32 = -1 }
struct DependencyNext { entity: const u8[:], edge: i32, weight: i32 }
struct DependencyEntry { visit: DependencyVisit, status: const u8[:], page: i32 = -1, ns: i32 = -1, pageid: i64 = 0 }
struct DependencyLimits { visits: i64 = 0, visit_omitted: i64 = 0, depth_omitted: i64 = 0, fanout_omitted: i64 = 0, frontier_omitted: i64 = 0, held_omitted: i64 = 0, selected_omitted: i64 = 0 }
fn dependency_weight(intent: RetrievalIntent, e: DependencyEdge) -> i32 {
    if e.kind == PlanEvidenceKind.Unresolved || warning_literal(e.role) { return if warning_relevant(e.role, intent) || (intent == RetrievalIntent.Code && starts_with(e.role, "cargo_")) { 1 } else { 0 }; }
    if e.role == "links" { return if intent == RetrievalIntent.Links { 2 } else { 0 }; }
    if e.role == "redirects" { return 10; }
    let role = edge_role(0, e.src, e.role);
    if role == EdgeRole.Code { return if intent == RetrievalIntent.Code || intent == RetrievalIntent.Schema { 9 } else { 5 }; }
    if role == EdgeRole.Schema || role == EdgeRole.SchemaAnchor { return if intent == RetrievalIntent.Schema { 10 } else if intent == RetrievalIntent.Code || intent == RetrievalIntent.Default || intent == RetrievalIntent.Game { 6 } else { 0 }; }
    if role == EdgeRole.Style || role == EdgeRole.StyleAnchor { return if intent == RetrievalIntent.Style { 10 } else if intent == RetrievalIntent.Code { 3 } else { 0 }; }
    if role == EdgeRole.Identity || role == EdgeRole.GameBridge || role == EdgeRole.GameData { return if intent == RetrievalIntent.Game || intent == RetrievalIntent.Acquisition { 10 } else if intent == RetrievalIntent.Default { 4 } else { 0 }; }
    return 0;
}
fn dependency_same(a: u8[:], b: u8[:]) -> bool {
    let at = dependency_title(a); let bt = dependency_title(b); return if at.len > 0 && bt.len > 0 { at == bt } else { a == b };
}
fn dependency_better(a: DependencyNext, b: DependencyNext, ix: DependencyIndex&) -> bool {
    let x = ix.edges[a.edge]; let y = ix.edges[b.edge];
    if x.kind != y.kind { return x.kind == PlanEvidenceKind.Direct || (x.kind == PlanEvidenceKind.Candidate && y.kind == PlanEvidenceKind.Unresolved); }
    if a.weight != b.weight { return a.weight > b.weight; }
    if a.entity != b.entity { return compare(a.entity, b.entity) < 0; }
    if x.role != y.role { return compare(x.role, y.role) < 0; }
    if x.owner != y.owner { return compare(ix.pages[x.owner].entity, ix.pages[y.owner].entity) < 0; }
    return x.line < y.line;
}
fn dependency_next(ix: DependencyIndex&, entity: u8[:], intent: RetrievalIntent, out: DependencyNext[..dependency_max_fanout]&, limits: DependencyLimits&, first_line: i64 = 0, last_line: i64 = 0) {
    fn add(candidate: DependencyNext) {
        for &stored in out { if dependency_same(stored.entity, candidate.entity) { if dependency_better(candidate, stored, ix) { stored = candidate; } return; } }
        if out.len < dependency_max_fanout { out.push(candidate); return; }
        limits.fanout_omitted++;
        var worst = 0; for row, i in out { if dependency_better(out[worst], row, ix) { worst = i; } }
        if dependency_better(candidate, out[worst], ix) { out[worst] = candidate; }
    }
    let head = ix.heads.get(entity); var cursor = if head { head } else { -1 };
    while cursor >= 0 {
        let e = ix.edges[cursor]; let weight = dependency_weight(intent, e);
        if weight > 0 && (first_line == 0 || (e.line >= first_line && e.line <= last_line)) { add(DependencyNext { e.target, cursor, weight }); } cursor = e.next;
    }
    let reverse = ix.identities.get(entity); cursor = if reverse { reverse } else { -1 };
    while cursor >= 0 {
        let e = ix.edges[cursor]; add(DependencyNext { e.src, cursor, 10 }); cursor = e.reverse;
    }
    sort(out) { a, b => dependency_better(a, b, ix) };
}
fn dependency_intent(s: u8[:]) -> bool { return s == "default" || retrieval_intent(s) != RetrievalIntent.Default; }
fn dependency_entity(s: u8[:]) -> bool {
    if s.len == 0 || s.len > 2048 || !source::valid_utf8(s) || !clean_field(s) || !entity_id(s) { return false; }
    if starts_with(s, "PageId:") { return canonical_natural(s[7..]) > 0; }
    let title = dependency_title(s);
    return if title.len > 0 { dependency_namespace(title) >= 0 } else { !starts_with(s, "Page:") && !starts_with(s, "TemplateParam:") && !starts_with(s, "LuaFunction:") };
}
fn dependency_candidate_literal(e: DependencyEdge) -> bool {
    // Candidate means this exact literal is conditional/ambiguous in source,
    // not that it is executed. Reading the referenced public structural page
    // is useful without turning the reference into a stronger claim.
    return e.kind == PlanEvidenceKind.Candidate && dependency_title(e.target).len > 0 &&
        (contains(["transcludes", "invokes", "requires", "loads_data", "loads_json_data", "calls function", "passes parameter"], e.role) || starts_with(e.role, "passes function argument:"));
}
fn dependency_query_scope(ix: DependencyIndex&, q: DependencyQuery) -> bool {
    if q.first_line == 0 && q.last_line == 0 && q.revision == 0 && q.content_sha256.len == 0 { return true; }
    if q.first_line < 1 || q.last_line < q.first_line || q.revision <= 0 || !source::valid_sha256(q.content_sha256) { return false; }
    let found: i32? = if starts_with(q.entity, "PageId:") { ix.ids.get(canonical_natural(q.entity[7..])) }
        else if starts_with(q.entity, "Page:") { ix.titles.get(q.entity[5..]) } else { null };
    if !found { return false; }
    let p = ix.pages[found]; var digest = str(""); corpus_digest_text(digest, p.digest);
    return p.revision == q.revision && digest == q.content_sha256 && q.last_line <= p.lines;
}

fn dependency_reason(out: u8[>..]&, ix: DependencyIndex&, edge: i32) {
    if edge < 0 { out.append("{\"kind\":\"explicit_seed\"}"); return; }
    let e = ix.edges[edge]; let p = ix.pages[e.owner]; out.append("{\"kind\":\"lexical_observation\",\"source\":"); json::format_string(out, e.src);
    context_field(out, "predicate", e.role); context_field(out, "target", e.target); context_field(out, "page", p.entity[5..]);
    format(out, ",\"pageid\":", p.id, ",\"revision\":", p.revision, ",\"line\":", e.line);
    context_field(out, "claim_confidence", plan_kind(e.kind)); context_field(out, "source_sha256", p.source_sha);
    out.append(",\"content_sha256\":"); corpus_json_digest(out, p.digest); out.push('}');
}
fn dependency_entry(out: u8[>..]&, ix: DependencyIndex&, row: DependencyEntry, mode: i64) {
    let v = row.visit; out.append("{\"entity\":"); json::format_string(out, v.entity); format(out, ",\"seed\":", v.seed + 1, ",\"depth\":", v.depth);
    context_field(out, "status", row.status);
    if mode == 0 {
        if row.pageid > 0 { context_field(out, "kind", "pageid"); format(out, ",\"pageid\":", row.pageid); }
        else { context_field(out, "kind", "title"); context_field(out, "title", dependency_title(v.entity)); format(out, ",\"ns\":", row.ns); }
    } else if mode == 1 {
        let p = ix.pages[row.page]; context_field(out, "title", p.entity[5..]); context_field(out, "model", p.model);
        format(out, ",\"ns\":", p.ns, ",\"pageid\":", p.id, ",\"revision\":", p.revision, ",\"latest\":");
        if p.latest > 0 { format(out, p.latest); } else { out.append("null"); }
        context_field(out, "source_sha256", p.source_sha); out.append(",\"content_sha256\":"); corpus_json_digest(out, p.digest);
    }
    out.append(",\"reason\":"); dependency_reason(out, ix, v.edge); out.push('}');
}
fn dependency_footer(out: u8[>..]&, limits: DependencyLimits, frontier: i64, selected: i64, held: i64) {
    format(out, "],\"coverage\":{\"visited\":", limits.visits, ",\"frontier\":", frontier, ",\"selected\":", selected, ",\"holds\":", held,
        ",\"visit_omitted\":", limits.visit_omitted, ",\"depth_omitted\":", limits.depth_omitted, ",\"fanout_omitted_observations\":", limits.fanout_omitted,
        ",\"frontier_omitted\":", limits.frontier_omitted, ",\"selected_omitted\":", limits.selected_omitted, ",\"holds_omitted\":", limits.held_omitted, "}}\n");
}
fn plan_dependencies(ix: DependencyIndex&, queries: DependencyQuery[:], max_depth: i64, page_limit: i64, byte_limit: i64, out: u8[>..]&, excluded: const u8[:][:] = []) -> bool {
    if ix.failed || queries.len < 1 || queries.len > dependency_max_queries || max_depth < 0 || max_depth > dependency_max_depth || page_limit < 1 || page_limit > dependency_max_frontier || byte_limit < 1024 || byte_limit > dependency_max_bytes { return false; }
    if excluded.len > 1000 { return false; }
    var skip_titles = dictionary<const u8[:], bool> {}; var skip_ids = dictionary<i64, bool> {};
    for key in excluded {
        if !dependency_entity(key) { return false; }
        if starts_with(key, "PageId:") { if !skip_ids.insert(canonical_natural(key[7..]), true) { return false; } }
        else if starts_with(key, "Page:") { if !skip_titles.insert(key[5..], true) { return false; } } else { return false; }
    }
    var limits = DependencyLimits {}; var queue: DependencyVisit[>..] = []; var keys = str(""); var seen = dictionary<const u8[:], bool> {};
    var intents: RetrievalIntent[>..] = [];
    var fkeys = dictionary<const u8[:], bool> {}; var skeys = dictionary<i32, bool> {}; var hkeys = dictionary<const u8[:], bool> {};
    var frontier: DependencyEntry[>..] = []; var selected: DependencyEntry[>..] = []; var holds: DependencyEntry[>..] = [];
    fn seen_visit(v: DependencyVisit, entity: u8[:], title: u8[:]) -> bool {
        let at = keys.len; format(keys, v.seed, "\t", if title.len > 0 { "Page:" } else { "" }, if title.len > 0 { title } else { entity });
        return !seen.insert(keys[at..], true);
    }
    fn hold(v: DependencyVisit, status: u8[:]) {
        // A hold's exact edge, not its literal text alone, identifies the
        // unresolved source. Avoid repeated instances across seed routes.
        let at = keys.len; format(keys, status, "\t", v.edge); if v.edge < 0 { format(keys, "\t", v.entity); }
        if !hkeys.insert(keys[at..], true) { return; }
        if holds.len >= dependency_max_visits { limits.held_omitted++; return; }
        holds.push(DependencyEntry { v, status });
    }
    fn missing(v: DependencyVisit, title: u8[:], ns: i64, id: i64) {
        if (id > 0 && skip_ids.contains(id)) || (title.len > 0 && skip_titles.contains(title)) { hold(v, "excluded_by_caller_scope"); return; }
        let at = keys.len; format(keys, if id > 0 { "I:" } else { "T:" }); if id > 0 { format(keys, id); } else { keys.append(title); }
        if !fkeys.insert(keys[at..], true) { return; }
        if frontier.len >= page_limit { limits.frontier_omitted++; return; }
        frontier.push(DependencyEntry { visit: v, status: if v.edge >= 0 && ix.edges[v.edge].kind == PlanEvidenceKind.Candidate { "candidate_literal_not_in_supplied_sources" } else { "not_in_supplied_sources" }, ns: ns as i32, pageid: id });
    }
    for q, i in queries {
        if !dependency_entity(q.entity) || !dependency_intent(q.intent) || !dependency_query_scope(ix, q) { return false; }
        intents.push(retrieval_intent(q.intent)); queue.push(DependencyVisit { q.entity, i as i32, 0 });
    }
    var cursor = 0;
    while cursor < queue.len {
        let v = queue[cursor]; cursor++;
        let requested_title = dependency_title(v.entity); var id: i64 = 0; var page: i32 = -1;
        if starts_with(v.entity, "PageId:") {
            id = canonical_natural(v.entity[7..]); let found = ix.ids.get(id); if found { page = found; }
        } else if requested_title.len > 0 { let found = ix.titles.get(requested_title); if found { page = found; } }
        // Both independently owned input roots may reach this lookup key.
        // A small local string avoids re-binding either borrowed reference.
        let entity = str(if page >= 0 { ix.pages[page].entity } else { v.entity }); let title = dependency_title(entity);
        if v.edge >= 0 {
            let e = ix.edges[v.edge];
            if e.kind != PlanEvidenceKind.Direct && !dependency_candidate_literal(e) { hold(v, if e.kind == PlanEvidenceKind.Unresolved { "unresolved_dependency" } else { "candidate_dependency" }); continue; }
            let owner = ix.pages[e.owner]; if owner.latest > owner.revision { hold(v, "historical_dependency_observation"); continue; }
        }
        if seen_visit(v, entity, title) { continue; }
        if limits.visits >= dependency_max_visits { limits.visit_omitted++; continue; } limits.visits++;
        if v.edge >= 0 && title.len > 0 && (!dependency_auto_namespace(dependency_namespace(title)) || dependency_auxiliary(title)) { hold(v, "explicit_scope_required"); continue; }
        if page >= 0 {
            let p = ix.pages[page];
            if skeys.insert(page, true) { selected.push(DependencyEntry { v, if p.latest > p.revision { "historical_revision" } else if p.latest == 0 { "latest_not_recorded" } else { "captured_current_revision" }, page }); }
            if p.latest > p.revision { hold(v, "newer_revision_available"); continue; }
            if p.state != DependencyPageState.Extracted { hold(v, if p.state == DependencyPageState.Opaque { "captured_opaque_model" } else { "source_extraction_failed" }); continue; }
        } else if title.len > 0 || id > 0 {
            let ns = if title.len > 0 { dependency_namespace(title) } else { -1 };
            if title.len > 0 && ns < 0 { hold(v, "unsupported_or_noncanonical_title"); continue; }
            missing(v, title, ns, id); continue;
        } else if starts_with(entity, "=") { hold(v, "unresolved_dependency"); continue; }
        var next: DependencyNext[..dependency_max_fanout] = []; dependency_next(ix, entity, intents[v.seed], next, limits, if v.depth == 0 { queries[v.seed].first_line } else { 0 }, if v.depth == 0 { queries[v.seed].last_line } else { 0 });
        if page < 0 && next.len == 0 { hold(v, "typed_observation_needed"); continue; }
        for child in next {
            if v.depth >= max_depth { limits.depth_omitted++; continue; }
            if queue.len >= dependency_max_visits * dependency_max_fanout { limits.visit_omitted++; continue; }
            queue.push(DependencyVisit { child.entity, v.seed, v.depth + 1, child.edge });
        }
    }
    var prefix = str("{\"format\":\"maintainer.dependency_plan.v1\",\"site\":"); json::format_string(prefix, corpus_site);
    prefix.append(",\"scope\":\"supplied_revisions_and_explicit_literal_frontier\",\"publish_authorized\":false,\"complete_namespace_claim\":false");
    format(prefix, ",\"depth_limit\":", max_depth, ",\"page_limit\":", page_limit, ",\"byte_limit\":", byte_limit, ",\"queries\":[");
    for q, i in queries { if i > 0 { prefix.push(','); } prefix.append("{\"entity\":"); json::format_string(prefix, q.entity); context_field(prefix, "intent", q.intent); if q.first_line > 0 { format(prefix, ",\"first_line\":", q.first_line, ",\"last_line\":", q.last_line, ",\"revision\":", q.revision); context_field(prefix, "content_sha256", q.content_sha256); } prefix.push('}'); }
    prefix.append("],\"excluded_targets\":["); for key, i in excluded { if i > 0 { prefix.push(','); } json::format_string(prefix, key); }
    prefix.append("],\"frontier\":["); let mid = "],\"selected\":["; let end = "],\"holds\":[";
    var reserve = str(""); var upper = limits; upper.frontier_omitted += frontier.len; upper.selected_omitted += selected.len; upper.held_omitted += holds.len;
    dependency_footer(reserve, upper, frontier.len, selected.len, holds.len); let fixed = prefix.len + mid.len + end.len + reserve.len;
    if fixed > byte_limit { return false; }
    var a = str(""); var b = str(""); var c = str(""); var an = 0; var bn = 0; var cn = 0;
    for mode in 3 {
        let rows = if mode == 0 { frontier[..] } else if mode == 1 { selected[..] } else { holds[..] };
        for entry in rows {
            var row = str(""); dependency_entry(row, ix, entry, mode);
            if fixed + a.len + b.len + c.len + row.len + 1 > byte_limit { if mode == 0 { limits.frontier_omitted++; } else if mode == 1 { limits.selected_omitted++; } else { limits.held_omitted++; } continue; }
            if mode == 0 { if an > 0 { a.push(','); } a.append(row); an++; } else if mode == 1 { if bn > 0 { b.push(','); } b.append(row); bn++; } else { if cn > 0 { c.push(','); } c.append(row); cn++; }
        }
    }
    var footer = str(""); dependency_footer(footer, limits, an, bn, cn);
    if prefix.len + a.len + mid.len + b.len + end.len + c.len + footer.len > byte_limit { return false; }
    out.append(prefix); out.append(a); out.append(mid); out.append(b); out.append(end); out.append(c); out.append(footer); return true;
}
