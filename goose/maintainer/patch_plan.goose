namespace maintainer;
import std;
import dictionary;
import json;
import profiling;
import source;

// Complete input records are mandatory. Never interpret a failed/empty game
// export or a partial last line as a legitimate mass deletion.
fn plan_text(text: u8[:], required: bool) -> bool {
    if text.len == 0 { return !required; }
    if text[text.len-1] != '\n' || !source::valid_utf8(text) { return false; }
    for ch in text { if ch < 32 && ch != '\t' && ch != '\n' { return false; } }
    return true;
}
fn plan_node(text: u8[:]) -> bool {
    let colon = find(text, ":");
    return colon > 0 && colon < text.len-1 && text[0] != '=' && trim(text) == text;
}
fn plan_wiki_entity(text: u8[:]) -> bool {
    return starts_with(text, "Page:") || starts_with(text, "CargoTable:") || starts_with(text, "CargoField:");
}
fn plan_wiki_only(text: u8[:]) -> bool {
    return plan_wiki_entity(text) || starts_with(text, "CSSClass:") || starts_with(text, "CSSId:") || starts_with(text, "ResourceLoader:") || starts_with(text, "Article:");
}
fn plan_triple(row: u8[:]) -> const u8[:], const u8[:], const u8[:], bool {
    let entity, remaining, first = split_once(row, '\t');
    let relation, target, second = split_once(remaining, '\t');
    let valid = first && second && plan_node(entity) && relation.len > 0 && trim(relation) == relation
        && target.len >= 2 && !contains(target, '\t') && (target[0] == '=' || plan_node(target));
    return entity, relation, target, valid;
}
fn plan_game(text: u8[:]) -> bool {
    if !plan_text(text, true) { return false; }
    var remaining: const u8[:] = text;
    while remaining.len > 0 {
        let row, tail, found = split_once(remaining, '\n'); remaining = tail;
        let entity, relation, target, valid = plan_triple(row);
        if !valid || plan_wiki_only(entity) || plan_wiki_only(target) { return false; }
    }
    return true;
}
fn plan_natural(text: u8[:]) -> i64 {
    if text.len == 0 { return -1; }
    for ch in text { if ch < '0' || ch > '9' { return -1; } }
    let value, ok = parse_int(text); return if ok && value >= 0 { value } else { -1 };
}

enum PlanEvidenceKind { Direct, Candidate, Unresolved }
struct PlanEvidence { page: const u8[:], revision: i64, line: i64, kind: PlanEvidenceKind, next: i32 }
struct PlanWikiFact { row: const u8[:], count: i64 = 1, evidence: i32 = -1, next_identity: i32 = -1 }
root struct PlanWiki {
    index: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    facts: PlanWikiFact[>..] = [], evidence: PlanEvidence[>..] = [],
    identity_heads: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    identities: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    held: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    revisions: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    conflicts: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    unverified: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    confirmed: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
}
fn plan_load_wiki(w: PlanWiki&, wiki: u8[:], evidence: u8[:]) -> bool {
    if !plan_text(wiki, false) || !plan_text(evidence, false) { return false; }
    var remaining: const u8[:] = wiki;
    while remaining.len > 0 {
        let row, tail, found = split_once(remaining, '\n'); remaining = tail;
        let src, role, dst, valid = plan_triple(row); if !valid { return false; }
        if starts_with(src, "Page:") && role == "revision" {
            if dst[0] != '=' { return false; }
            let revision = plan_natural(dst[1..]);
            if revision <= 0 || dst != str("=", revision) { return false; }
        }
        let existing = w.index.get(row);
        if existing { w.facts[existing].count++; continue; }
        if w.facts.len >= 2147483647 { return false; }
        w.index.insert(row, w.facts.len as i32); w.facts.push(PlanWikiFact { row });
        if starts_with(src, "Page:") {
            if role == "game identity" || role == "game identity unresolved" || role == "revision" {
                let head: i32& = w.identity_heads.get_or_insert(src, -1);
                w.facts[w.facts.len-1].next_identity = head; head = (w.facts.len-1) as i32;
            }
            if role == "game identity" && dst[0] != '=' { let count: i32& = w.identities.get_or_insert(src, 0); count++; }
            if role == "game identity unresolved" { w.held.get_or_insert(src, true); }
        }
    }
    var evidence_rest: const u8[:] = evidence;
    while evidence_rest.len > 0 {
        let row, tail, found = split_once(evidence_rest, '\n'); evidence_rest = tail;
        let fields = split(row, '\t'); if fields.len != 7 { return false; }
        let key = row[..fields[0].len+fields[1].len+fields[2].len+2];
        let index = w.index.get(key); guard index else { return false; }
        let page = fields[3]; let revision = plan_natural(fields[4]); let line = plan_natural(fields[5]);
        if page.len == 0 || trim(page) != page || revision <= 0 || line < 0 { return false; }
        let kind = if fields[6] == "direct" { PlanEvidenceKind.Direct } else if fields[6] == "candidate" { PlanEvidenceKind.Candidate } else if fields[6] == "unresolved" { PlanEvidenceKind.Unresolved } else { return false; };
        // Line zero denotes direct page metadata only, never a content
        // assertion. Metadata and its witness must agree exactly.
        let metadata = starts_with(fields[0], "Page:") && fields[1] == "revision";
        if line == 0 || metadata {
            if !metadata || line != 0 || kind != PlanEvidenceKind.Direct || fields[0][5..] != page || fields[2] != str("=", revision) { return false; }
        }
        if w.evidence.len >= 2147483647 { return false; }
        let earlier = w.revisions.get_or_insert(page, revision);
        if earlier != revision { w.conflicts.get_or_insert(page, true); }
        w.evidence.push(PlanEvidence { page, revision, line, kind, w.facts[index].evidence });
        w.facts[index].evidence = (w.evidence.len-1) as i32;
        if starts_with(fields[0], "Page:") && fields[1] == "game identity" && kind == PlanEvidenceKind.Unresolved {
            w.held.get_or_insert(fields[0], true);
        }
    }
    // A revision literal is an independent observed constraint, even if its
    // evidence was omitted. Do not silently use newer direct content evidence
    // to override a stale or unverified revision metadata fact.
    var declared = dictionary<const u8[:], i64> {};
    for fact in w.facts {
        let src, role, dst, valid = plan_triple(fact.row);
        if !starts_with(src, "Page:") || role != "revision" { continue; }
        let page = src[5..]; let revision = plan_natural(dst[1..]);
        let earlier = declared.get_or_insert(page, revision);
        let observed = w.revisions.get(page);
        if earlier != revision || (observed && observed != revision) { w.conflicts.get_or_insert(page, true); }
        if fact.evidence < 0 { w.unverified.get_or_insert(page, true); }
        else { w.confirmed.get_or_insert(page, true); }
    }
    return true;
}
fn plan_kind(kind: PlanEvidenceKind) -> const u8[:] {
    return if kind == PlanEvidenceKind.Direct { "direct" } else if kind == PlanEvidenceKind.Candidate { "candidate" } else { "unresolved" };
}
fn plan_write_triple(out: u8[>..]&, row: u8[:]) {
    let src, role, dst, valid = plan_triple(row);
    out.append("\"source\":"); json::format_string(out, src);
    out.append(",\"relation\":"); json::format_string(out, role);
    out.append(",\"target\":"); json::format_string(out, dst);
}
fn plan_write_evidence(out: u8[>..]&, w: PlanWiki&, fact: i32) {
    out.append("[");
    var cursor = w.facts[fact].evidence; var first = true;
    while cursor >= 0 {
        let e = &w.evidence[cursor];
        if !first { out.push(','); } first = false;
        out.append("{\"page\":"); json::format_string(out, e.page);
        format(out, ",\"revision\":", e.revision, ",\"line\":", e.line, ",\"confidence\":");
        json::format_string(out, plan_kind(e.kind));
        if w.conflicts.contains(e.page) { out.append(",\"revision_conflict\":true"); }
        if w.unverified.contains(e.page) { out.append(",\"revision_unverified\":true"); }
        out.push('}'); cursor = e.next;
    }
    out.push(']');
}
// Direct means an unambiguous observation of this explicit edge, not proof
// that the game client contains the identity or that the page needs an edit.
fn plan_edge_kind(w: PlanWiki&, fact: i32, origin: u8[:]) -> PlanEvidenceKind {
    var cursor = w.facts[fact].evidence;
    if cursor < 0 { return PlanEvidenceKind.Candidate; }
    var result = PlanEvidenceKind.Direct;
    while cursor >= 0 {
        let e = &w.evidence[cursor];
        if e.kind == PlanEvidenceKind.Unresolved || w.conflicts.contains(e.page) || w.unverified.contains(e.page) { return PlanEvidenceKind.Unresolved; }
        if e.kind == PlanEvidenceKind.Candidate || !w.confirmed.contains(e.page) || (origin.len > 0 && e.page != origin) { result = PlanEvidenceKind.Candidate; }
        cursor = e.next;
    }
    return result;
}
fn plan_page_hold(w: PlanWiki&, page: u8[:]) -> bool {
    let identities = w.identities.get(page);
    return w.held.contains(page) || (identities && identities > 1) || (starts_with(page, "Page:") && (w.conflicts.contains(page[5..]) || w.unverified.contains(page[5..])));
}

fn plan_write_page(out: u8[>..]&, w: PlanWiki&, entity: u8[:]) {
    if !starts_with(entity, "Page:") { return; }
    let title = entity[5..]; let revision = w.revisions.get(title);
    out.append(",\"page_revision\":");
    if revision && w.confirmed.contains(title) && !w.conflicts.contains(title) && !w.unverified.contains(title) { format(out, revision); } else { out.append("null"); }
    if w.conflicts.contains(title) { out.append(",\"page_revision_conflict\":true"); }
    if w.unverified.contains(title) { out.append(",\"page_revision_unverified\":true"); }
    if revision && !w.confirmed.contains(title) && !w.unverified.contains(title) { format(out, ",\"observed_revision\":", revision, ",\"page_revision_unconfirmed\":true"); }
    if !plan_page_hold(w, entity) { return; }
    let identities = w.identities.get(entity);
    out.append(",\"identity_observation_count\":"); format(out, if identities { identities as i64 } else { 0 });
    out.append(",\"hold_evidence\":[");
    let head = w.identity_heads.get(entity); var cursor = if head { head } else { -1 }; var first = true;
    while cursor >= 0 {
        let fact = &w.facts[cursor];
        if !first { out.push(','); } first = false;
        out.push('{'); plan_write_triple(out, fact.row);
        out.append(",\"wiki_evidence\":"); plan_write_evidence(out, w, cursor); out.push('}');
        cursor = fact.next_identity;
    }
    out.push(']');
}
struct PlanChanges { records: i64 = 0, occurrences: i64 = 0 }
fn plan_changes(s: profiling::Snapshot&, other: profiling::Snapshot&, side: u8[:], roots: i32[>..]&, out: u8[>..]&, first: bool&) -> PlanChanges {
    var totals = PlanChanges {};
    var changed: i32[>..] = [];
    for row, i in s.records {
        let matching = other.counts.get(row); var count = s.occurrences[i];
        if matching { count -= matching; }
        if count <= 0 { continue; }
        changed.push(i as i32); totals.records++; totals.occurrences += count;
    }
    sort(changed) { a, b => compare(s.records[a], s.records[b]) < 0 };
    for index in changed {
        let row = s.records[index]; let src, role, target, valid = plan_triple(row);
        let matching = other.counts.get(row); var count = s.occurrences[index]; if matching { count -= matching; }
        let id = s.nodes.get(src); guard id else { abort("missing changed source"); }
        roots.push(id);
        if !first { out.push(','); } first = false;
        out.append("{\"side\":"); json::format_string(out, side);
        format(out, ",\"count\":", count, ","); plan_write_triple(out, row); out.push('}');
    }
    return totals;
}
struct PlanPath { depth: i32 = -1, via: i32 = -1, fact: i32 = -1 }
struct PlanCandidates { total: i64 = 0, emitted: i64 = 0, depth_withheld: i64 = 0, limit_withheld: i64 = 0 }
const plan_max_hops = 12;

// Pick one shortest witness per side. The two graphs are never united: a
// deleted predecessor cannot be used to explain an added fact.
fn plan_candidates(s: profiling::Snapshot&, w: PlanWiki&, roots: i32[:], side: u8[:], limit: i64, out: u8[>..]&, first: bool&) -> PlanCandidates {
    var totals = PlanCandidates {};
    if roots.len == 0 { return totals; }
    var paths: PlanPath[>..] = []; paths.resize(s.names.len, PlanPath {});
    var queue: i32[>..] = [];
    for root in roots {
        if paths[root].depth < 0 { paths[root].depth = 0; queue.push(root); }
    }
    var i = 0;
    var candidates: i32[>..] = [];
    while i < queue.len {
        let current = queue[i]; i++;
        let depth = paths[current].depth;
        s.graph.each(current, true) { e =>
            if paths[e.src].depth < 0 {
                paths[e.src] = PlanPath { depth+1, current, e.element };
                queue.push(e.src);
                if plan_wiki_entity(s.names[e.src]) { candidates.push(e.src); }
            } else if paths[e.src].depth == depth+1 {
                let edge = s.records[e.element]; let prior_edge = s.records[paths[e.src].fact];
                var prefer = compare(edge, prior_edge) < 0;
                if depth == 0 && starts_with(s.names[e.src], "Page:") {
                    // Prefer an explicit direct mapping to a generic link at
                    // the same distance. Otherwise preserve lexical order.
                    let src, role, dst, valid = plan_triple(edge);
                    let before, prior_role, previous, ok = plan_triple(prior_edge);
                    let exact = w.index.get(edge); let prior = w.index.get(prior_edge);
                    let direct = exact && (role == "game identity" || starts_with(role, "game dependency ")) && plan_edge_kind(w, exact, src[5..]) == PlanEvidenceKind.Direct;
                    let was_direct = prior && (prior_role == "game identity" || starts_with(prior_role, "game dependency ")) && plan_edge_kind(w, prior, src[5..]) == PlanEvidenceKind.Direct;
                    if direct != was_direct { prefer = direct; }
                }
                if prefer { paths[e.src] = PlanPath { depth+1, current, e.element }; }
            }
        };
    }
    sort(candidates) { a, b => if paths[a].depth != paths[b].depth { paths[a].depth < paths[b].depth } else { compare(s.names[a], s.names[b]) < 0 } };
    totals.total = candidates.len;
    for id in candidates {
        let hops = paths[id].depth;
        if hops > plan_max_hops { totals.depth_withheld++; continue; }
        if totals.emitted >= limit { totals.limit_withheld++; continue; }
        totals.emitted++;
        let entity = s.names[id];
        var root = id; var unresolved = plan_page_hold(w, entity); var all_direct = true;
        while paths[root].via >= 0 {
            let p = paths[root]; let edge = s.records[p.fact]; let wiki = w.index.get(edge);
            if wiki {
                let src, role, target, valid = plan_triple(edge);
                let kind = plan_edge_kind(w, wiki, if starts_with(src, "Page:") { src[5..] } else { "" });
                if kind != PlanEvidenceKind.Direct { all_direct = false; }
                if kind == PlanEvidenceKind.Unresolved { unresolved = true; }
            }
            if plan_page_hold(w, s.names[root]) { unresolved = true; }
            root = p.via;
        }
        let source, relation, target, valid = plan_triple(s.records[paths[id].fact]);
        let explicit = starts_with(entity, "Page:") && hops == 1 && all_direct && (relation == "game identity" || starts_with(relation, "game dependency "));
        let confidence = if unresolved { "unresolved" } else if explicit { "direct" } else { "candidate" };
        let reason = if unresolved { "held_or_ambiguous_evidence" } else if explicit { "explicit_identity_or_dependency" } else { "reverse_dependency_witness" };
        if !first { out.push(','); } first = false;
        out.append("{\"side\":"); json::format_string(out, side);
        out.append(",\"entity\":"); json::format_string(out, entity);
        out.append(",\"changed_source\":"); json::format_string(out, s.names[root]);
        format(out, ",\"hops\":", hops, ",\"confidence\":"); json::format_string(out, confidence);
        out.append(",\"reason\":"); json::format_string(out, reason);
        out.append(",\"relationship\":"); json::format_string(out, if explicit && relation == "game identity" { "identity_observation" } else if explicit { "explicit_dependency" } else { "indirect_or_candidate" });
        plan_write_page(out, w, entity);
        out.append(",\"disposition\":\"review_only\",\"witness\":[");
        var node = id; var step = 0;
        while paths[node].via >= 0 {
            let p = paths[node]; let row = s.records[p.fact]; let wiki = w.index.get(row);
            if step > 0 { out.push(','); } step++;
            out.push('{'); plan_write_triple(out, row);
            if !wiki || s.occurrences[p.fact] > w.facts[wiki].count {
                out.append(",\"game_snapshot\":"); json::format_string(out, if side == "removed" { "old" } else { "new" });
            }
            if wiki {
                out.append(",\"wiki_evidence\":"); plan_write_evidence(out, w, wiki);
                let src, role, target, valid = plan_triple(row);
                out.append(",\"edge_confidence\":"); json::format_string(out, plan_kind(plan_edge_kind(w, wiki, if starts_with(src, "Page:") { src[5..] } else { "" })));
            }
            out.push('}'); node = p.via;
        }
        out.append("]}");
    }
    return totals;
}

fn plan_patch(old_facts: u8[:], new_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if limit < 0 || !plan_game(old_facts) || !plan_game(new_facts) { return false; }
    var wiki = PlanWiki {};
    if !plan_load_wiki(wiki, wiki_facts, evidence) { return false; }
    var old_graph = profiling::Graph {}; var new_graph = profiling::Graph {};
    var old = profiling::Snapshot { old_graph }; var now = profiling::Snapshot { new_graph };
    if !old.load_facts(old_facts, wiki_facts) || !now.load_facts(new_facts, wiki_facts) { return false; }
    // Both sides use exactly the same overlay, so its counts cancel.
    var removed: i32[>..] = []; var added: i32[>..] = [];
    out.append("{\"schema\":1,\"policy\":\"review_only\",\"coverage\":\"provided_facts_only\",\"max_witness_hops\":");
    format(out, plan_max_hops, ",\"candidate_limit\":", limit, ",\"changed_facts\":[");
    var first = true;
    let before = plan_changes(old, now, "removed", removed, out, first);
    let after = plan_changes(now, old, "added", added, out, first);
    format(out, "],\"change_counts\":{\"removed_records\":", before.records, ",\"removed_occurrences\":", before.occurrences,
        ",\"added_records\":", after.records, ",\"added_occurrences\":", after.occurrences, "},\"review_candidates\":[");
    first = true;
    let a = plan_candidates(old, wiki, removed, "removed", limit, out, first);
    let b = plan_candidates(now, wiki, added, "added", limit-a.emitted, out, first);
    let omitted = a.limit_withheld+b.limit_withheld; let deep = a.depth_withheld+b.depth_withheld;
    format(out, "],\"candidate_counts\":{\"total\":", a.total+b.total, ",\"emitted\":", a.emitted+b.emitted,
        ",\"withheld_by_limit\":", omitted, ",\"withheld_by_depth\":", deep, ",\"complete\":", if omitted == 0 && deep == 0 { "true" } else { "false" },
        ",\"unit\":\"entity_side_pairs\",\"removed_total\":", a.total, ",\"removed_emitted\":", a.emitted, ",\"added_total\":", b.total, ",\"added_emitted\":", b.emitted, "},\"wiki_holds\":[");
    var holds: i64 = 0; var shown: i64 = 0;
    for fact, index in wiki.facts {
        let src, role, target, valid = plan_triple(fact.row);
        if !starts_with(src, "Page:") || role != "game identity unresolved" { continue; }
        holds++;
        if shown >= limit { continue; }
        if shown > 0 { out.push(','); } shown++;
        out.push('{'); plan_write_triple(out, fact.row);
        out.append(",\"wiki_evidence\":"); plan_write_evidence(out, wiki, index as i32); out.push('}');
    }
    format(out, "],\"hold_counts\":{\"total\":", holds, ",\"emitted\":", shown, ",\"withheld\":", holds-shown,
        "},\"witness_policy\":\"one_shortest_path_per_entity_per_side_not_exhaustive\",\"render_status\":\"not_evaluated\"}\n");
    return true;
}
