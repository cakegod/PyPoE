namespace maintainer;
import .retrieval;
import .passages;
import std;
import json;
import dictionary;
import source;
import profiling;

// A task is an explicit typed relation path, not a natural-language ranking
// guess. Intermediate vertices retain one deterministic representative path;
// exact terminal facts are deduplicated separately. No absent fact is inferred
// from a partial index or a reached traversal bound.
const task_max_requirements = 32;
const task_max_step = 6;
const task_max_paths = 4096;
const task_max_inspected = 100000;
const task_max_planned_rows = 6000;
enum TaskDirection { Out, In, Either }
enum TaskOrigin { Any, Game, Wiki }
struct TaskStep {
    relation:        const u8[:], direction: TaskDirection = TaskDirection.Out,
    target:          const u8[:]                           = "", origin: TaskOrigin = TaskOrigin.Any,
    verified_direct: bool                                  = false,
}
struct TaskRequirement {
    name: const u8[:], anchor: const u8[:], steps: const TaskStep[:], limit: i64,
}
struct TaskPath {
    node: i32, facts: i32[6] = [-1; 6], reverse: u8 = 0, wiki: u8 = 0,
}
struct TaskMatch { path: TaskPath, requirement: i32, first: i32 = -1 }
struct TaskEdge { fact: i32, neighbor: i32, reverse: bool, wiki: bool }
struct TaskState {
    first: i32  = 0, count: i32 = 0, found: i64 = 0, inspected: i64 = 0, anchor_found: bool = false,
    cut:   bool = false, retained: i64 = 0, rows_omitted: i64 = 0, bytes_omitted: i64 = 0,
}
fn task_valid(r: TaskRequirement) -> bool {
    if r.name.len > 128 || !clean_field(r.name) || !source::valid_utf8(r.name) || !entity_id(r.anchor) ||
        !source::valid_utf8(r.anchor) || r.anchor.len > 4096 || r.steps.len < 1 || r.steps.len > task_max_step ||
        r.limit < 1 || r.limit > 100 { return false; }
    for step in r.steps {
        if !clean_field(step.relation) || trim(step.relation) != step.relation || step.relation.len > 256 || !source::valid_utf8(step.relation) ||
           (step.target.len > 0 && (!clean_field(step.target) || !source::valid_utf8(step.target) || step.target.len > 4096 ||
              (if step.target[0] == '=' { step.target.len < 2 } else { !entity_id(step.target) }))) { return false; }
    }
    return true;
}
fn task_edge_allowed(ix: Retrieval&, fact: i32, step: TaskStep) -> bool, bool {
    let flags = ix.origins[fact];
    let wiki = step.origin == TaskOrigin.Wiki || (step.origin == TaskOrigin.Any && (flags & 1) == 0);
    if (wiki && (flags & 2) == 0) || (!wiki && (flags & 1) == 0) { return false, false; }
    if wiki && step.verified_direct {
        let c = ix.citation_of[fact];
        if c < 0 || ix.citations[c].direct < 0 || ix.citations[c].confidence != 0 || ix.citations[c].revision_status != 0 { return false, false; }
    }
    return true, wiki;
}
fn task_collect(snapshot: profiling::Snapshot&, ix: Retrieval&, r: TaskRequirement, req: i32, matches: TaskMatch[>..]&, state: TaskState&) {
    state.first = matches.len as i32;
    let seed = snapshot.nodes.get(r.anchor); guard seed else { return; }
    state.anchor_found = true;
    var current: TaskPath[>..<] = []; current.push(TaskPath { node: seed });
    let graph = snapshot.graph;
    for step, depth in r.steps {
        var next: TaskPath[>..] = [];
        var nodes = dictionary<i32, bool> {};
        var terminals = dictionary<i64, bool> {};
        let last = depth + 1 == r.steps.len;
        for path in current {
            if path.node < 0 || state.inspected >= task_max_inspected { if state.inspected >= task_max_inspected { state.cut = true; } continue; }
            var edges: TaskEdge[>..] = [];
            fn collect(fact: i32, neighbor: i32, reverse: bool) {
                if state.inspected >= task_max_inspected { state.cut = true; return; }
                state.inspected++;
                let row = snapshot.records[fact]; let src, rest, a = split_once(row, '\t'); let pred, target, b = split_once(rest, '\t');
                if pred != step.relation || (neighbor < 0 && !last) { return; }
                let endpoint = if reverse { src } else { target };
                if step.target.len > 0 && endpoint != step.target { return; }
                let allowed, wiki = task_edge_allowed(ix, fact, step); if !allowed { return; }
                if edges.len >= task_max_paths { state.cut = true; return; }
                edges.push(TaskEdge { fact, neighbor, reverse, wiki });
            }
            for reverse in [false, true] {
                if (reverse && step.direction == TaskDirection.Out) || (!reverse && step.direction == TaskDirection.In) { continue; }
                var cursor = if reverse { graph.heads[path.node].incoming } else { graph.heads[path.node].outgoing };
                while cursor >= 0 && state.inspected < task_max_inspected {
                    let e = graph.edges[cursor]; collect(e.element, if reverse { e.src } else { e.dst }, reverse);
                    cursor = if reverse { e.prev } else { e.next };
                }
                if cursor >= 0 { state.cut = true; }
            }
            if last && step.direction != TaskDirection.In {
                let head = ix.literal_head[path.node];
                for start in [head.outgoing, head.incoming] {
                    var at = start;
                    while at >= 0 && state.inspected < task_max_inspected { collect(at, -1, false); at = ix.literal_next[at]; }
                    if at >= 0 { state.cut = true; }
                }
            }
            sort(edges) { a, b =>
                let d = compare(snapshot.records[a.fact], snapshot.records[b.fact]);
                if d != 0 { d < 0 } else { !a.reverse && b.reverse }
            };
            for e in edges {
                var route = path; route.node = e.neighbor; route.facts[depth] = e.fact;
                if e.reverse { route.reverse |= (1 as u8) << depth; }
                if e.wiki { route.wiki |= (1 as u8) << depth; }
                if last {
                    let key = 2 * (e.fact as i64) + (if e.reverse { 1 } else { 0 });
                    if !terminals.insert(key, true) { continue; }
                    state.found++;
                    if state.count < r.limit { matches.push(TaskMatch { route, req }); state.count++; }
                } else if nodes.insert(e.neighbor, true) {
                    if next.len >= task_max_paths { state.cut = true; continue; }
                    next.push(route);
                }
            }
        }
        if last { break; }
        current.clear(); current.append(next);
        if current.len == 0 { break; }
    }
}
fn task_witness(out: u8[>..]&, snapshot: profiling::Snapshot&, ix: Retrieval&, r: TaskRequirement, path: TaskPath, depth: i64, rank: i64) {
    let f = path.facts[depth]; let wiki = (path.wiki & ((1 as u8) << depth)) != 0;
    let cite_id = ix.citation_of[f];
    let first = if wiki && cite_id >= 0 { let c = ix.citations[cite_id]; if c.direct >= 0 { c.direct } else if c.candidate >= 0 { c.candidate } else { c.unresolved } } else { -1 };
    let cite = if !wiki { "\t\t\tgame_fact" } else if first >= 0 { ix.evidence[first] } else { "\t\t\tunresolved" };
    let confidence = if !wiki { "game_fact" } else if first >= 0 { confidence_labels[ix.citations[cite_id].confidence] } else { "unresolved" };
    let revision = if !wiki { "not_applicable" } else if first >= 0 { revision_labels[ix.citations[cite_id].revision_status] } else { "missing" };
    let src, rest, a = split_once(snapshot.records[f], '\t'); let predicate, target, b = split_once(rest, '\t');
    format(out, rank, "\t", if starts_with(target, "=") { depth } else { depth + 1 }, "\t", r.anchor, "\texact_id\t1\t", snapshot.records[f], "\t", if wiki { "wiki" } else { "game" }, "\t", cite, "\t", confidence, "\t", revision, "\ttruncated\n");
}
fn task_footer(out: u8[>..]&, requests: TaskRequirement[:], states: TaskState[:], reserve: bool = false) {
    out.append("],\"requirements\":[");
    for s, i in states {
        if i > 0 { out.push(','); } let r = requests[i]; out.append("{\"name\":"); json::format_string(out, r.name);
        context_field(out, "anchor", r.anchor);
        context_field(out, "status", if reserve { "traversal_or_budget_truncated" } else if s.cut || s.found > s.retained { "traversal_or_budget_truncated" } else if s.found == 0 { "no_indexed_match" } else { "within_bounds" });
        format(out, ",\"anchor_found\":", if s.anchor_found { "true" } else { "false" }, ",\"inspected\":", s.inspected,
            ",\"distinct_terminal_matches_seen\":", s.found, ",\"enumeration_truncated\":", if reserve || s.cut { "true" } else { "false" },
            ",\"retained_paths\":", if reserve { s.found } else { s.retained }, ",\"omitted_by_requirement_limit\":", s.found - s.count,
            ",\"omitted_by_row_budget\":", if reserve { s.found } else { s.rows_omitted }, ",\"omitted_by_byte_budget\":", if reserve { s.found } else { s.bytes_omitted }, "}");
    }
    out.append("]}\n");
}
fn task_route(out: u8[>..]&, m: TaskMatch, r: TaskRequirement, hits: PassageHit[:], passages: Passage[:], bytes: u8[:], quotes: bool) {
    format(out, "{\"requirement\":", m.requirement + 1, ",\"steps\":[");
    var ids: i32[..6] = [];
    for i in r.steps.len {
        if i > 0 { out.push(','); } let h = hits[m.first + i]; let status = if h.status == SourceStatus.Present && !quotes { SourceStatus.Budget } else { h.status };
        var passage_id = 0;
        if status == SourceStatus.Present {
            var found = -1; for id, j in ids { if id == h.passage { found = j; break; } }
            if found >= 0 { passage_id = found + 1; } else { ids.push(h.passage); passage_id = ids.len; }
        }
        format(out, "{\"reverse\":", if (m.path.reverse & ((1 as u8) << i)) != 0 { "true" } else { "false" });
        context_fact_fields(out, h, passage_id, status);
    }
    out.append("],\"passages\":["); for id, i in ids { if i > 0 { out.push(','); } context_passage(out, passages[id], bytes, i + 1); } out.append("]}");
}
fn task_retrieve(game: u8[:], wiki: u8[:], evidence: u8[:], snapshots: const u8[:][:], requests: TaskRequirement[:], row_budget: i64, byte_budget: i64, out: u8[>..]&) -> bool {
    if requests.len < 1 || requests.len > task_max_requirements || row_budget < 1 || row_budget > 1000 || byte_budget < 1024 || byte_budget > context_max_bytes { return false; }
    var names = dictionary<const u8[:], bool> {}; var total = 0;
    for r in requests { if !task_valid(r) || !names.insert(r.name, true) { return false; } total += r.steps.len * r.limit; }
    if total > task_max_planned_rows { return false; }
    var graph = profiling::Graph {}; var snapshot = profiling::Snapshot { graph }; var index = Retrieval {};
    if !load_retrieval(snapshot, index, game, wiki, evidence) { return false; }
    var matches: TaskMatch[>..] = []; var states: TaskState[>..] = []; var largest = 0;
    for r, i in requests { var s = TaskState {}; task_collect(snapshot, index, r, i as i32, matches, s); largest = max(largest, s.count); states.push(s); }
    var selected: i32[>..] = []; var tsv = str(retrieval_header); var rows = 0;
    // Allocate complete routes in rank-major requirement order. A requirement
    // whose next path does not fit retains its prefix; other requests proceed.
    for rank in largest {
        for &s, i in states {
            if rank >= s.count { continue; }
            let r = requests[i]; if s.rows_omitted > 0 || r.steps.len > row_budget - rows { s.rows_omitted++; continue; }
            let m = &matches[s.first + rank]; var route = str("");
            for d in r.steps.len { task_witness(route, snapshot, index, r, m.path, d, rows + d + 1); }
            if route.len > max_fact_bytes - tsv.len { s.rows_omitted++; continue; }
            m.first = rows as i32; rows += r.steps.len; selected.push(s.first + rank as i32); tsv.append(route);
        }
    }
    var hits: PassageHit[>..] = []; var pages = dictionary<const u8[:], i32> {}; var passages: Passage[>..] = []; var text = str("");
    let valid, coverage = context_hits(tsv, hits, pages);
    if !valid || !prepare_context(hits, pages, snapshots, passages, text) { return false; }
    var prefix = str("{\"format\":\"maintainer.task_retrieval.v1\",\"policy\":\"review_only\",\"untrusted_data\":true,\"row_budget\":", row_budget, ",\"byte_limit\":", byte_budget, ",\"routes\":[");
    var footer = str(""); task_footer(footer, requests, states, true);
    if prefix.len + footer.len > byte_budget { return false; }
    var body = str("");
    for id in selected {
        let m = matches[id]; let s = &states[m.requirement]; let r = requests[m.requirement];
        if s.bytes_omitted > 0 { s.bytes_omitted++; continue; }
        var route = str(""); task_route(route, m, r, hits, passages, text, true);
        let separator = if body.len > 0 { 1 } else { 0 };
        if route.len > byte_budget - prefix.len - footer.len - body.len - separator {
            route.clear(); task_route(route, m, r, hits, passages, text, false);
        }
        if route.len > byte_budget - prefix.len - footer.len - body.len - separator { s.bytes_omitted++; continue; }
        if separator > 0 { body.push(','); } body.append(route); s.retained++;
    }
    footer.clear(); task_footer(footer, requests, states);
    if prefix.len + body.len + footer.len > byte_budget { return false; }
    out.append(prefix); out.append(body); out.append(footer); return true;
}
