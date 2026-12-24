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
    if text[text.len - 1] != '\n' || !source::valid_utf8(text) { return false; }
    for ch in text { if ch < 32 && ch != '\t' && ch != '\n' { return false; } }
    return true;
}
fn plan_node(text: u8[:]) -> bool {
    let colon = find(text, ":");
    return colon > 0 && colon < text.len - 1 && text[0] != '=' && trim(text) == text;
}
fn plan_wiki_entity(text: u8[:]) -> bool {
    return starts_with(text, "Page:") || starts_with(text, "CargoTable:") || starts_with(text, "CargoField:");
}
fn wiki_only_node(text: u8[:]) -> bool {
    return plan_wiki_entity(text) || starts_with(text, "CSSClass:") || starts_with(text, "CSSId:") || starts_with(text, "ResourceLoader:") || starts_with(text, "Article:") || starts_with(text, "TemplateParam:") || starts_with(text, "LuaFunction:");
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
        if !valid || wiki_only_node(entity) || wiki_only_node(target) { return false; }
    }
    return true;
}
fn plan_natural(text: u8[:]) -> i64 {
    if text.len == 0 { return -1; }
    for ch in text { if ch < '0' || ch > '9' { return -1; } }
    let value, ok = parse_int(text); return if ok && value >= 0 { value } else { -1 };
}

// Both readers keep revision metadata and cited revisions as independent
// constraints. The planner additionally counts unwitnessed distinct metadata
// facts, including one unwitnessed alternative in a conflicting declaration.
struct PageRevision { metadata: i64 = 0, observed: i64 = 0, pending: i32 = 0, witnessed: bool = false, conflict: bool = false }
fn revision_claim(revisions: dictionary<const u8[:], PageRevision>&, page: u8[:], revision: i64, metadata: bool) -> PageRevision& {
    let claim: PageRevision& = revisions.get_or_insert(page, PageRevision {});
    if (claim.metadata > 0 && claim.metadata != revision) || (claim.observed > 0 && claim.observed != revision) { claim.conflict = true; }
    let value: i64& = if metadata { claim.metadata } else { claim.observed };
    if value == 0 { value = revision; }
    return claim;
}
fn revision_held(c: PageRevision) -> bool { return c.conflict || c.pending > 0; }
fn revision_verified(c: PageRevision) -> bool { return c.witnessed && !revision_held(c); }

enum PlanEvidenceKind { Direct, Candidate, Unresolved }
struct PlanEvidence { page: const u8[:], revision: i64, line: i64, kind: PlanEvidenceKind, next: i32 }
struct PlanWikiFact { row: const u8[:], count: i64 = 1, evidence: i32 = -1, next_identity: i32 = -1 }
root struct PlanWiki {
    index:          dictionary<const u8[:], i32>          = dictionary<const u8[:], i32> {},
    facts:          PlanWikiFact[>..]                     = [], evidence: PlanEvidence[>..] = [],
    identity_heads: dictionary<const u8[:], i32>          = dictionary<const u8[:], i32> {},
    identities:     dictionary<const u8[:], i32>          = dictionary<const u8[:], i32> {},
    held:           dictionary<const u8[:], bool>         = dictionary<const u8[:], bool> {},
    revisions:      dictionary<const u8[:], PageRevision> = dictionary<const u8[:], PageRevision> {},
}
fn revision_at(w: PlanWiki&, page: u8[:]) -> PageRevision {
    let found = w.revisions.get(page); return if found { found } else { PageRevision {} };
}
fn plan_load_wiki(w: PlanWiki&, wiki: u8[:], evidence: u8[:]) -> bool {
    if !plan_text(wiki, false) || !plan_text(evidence, false) { return false; }
    var remaining: const u8[:] = wiki;
    while remaining.len > 0 {
        let row, tail, found = split_once(remaining, '\n'); remaining = tail;
        let src, role, dst, valid = plan_triple(row); if !valid { return false; }
        let existing = w.index.get(row);
        if existing { w.facts[existing].count++; continue; }
        if w.facts.len >= 2147483647 { return false; }
        if starts_with(src, "Page:") && role == "revision" {
            if dst[0] != '=' { return false; }
            let revision = plan_natural(dst[1..]);
            if revision <= 0 || dst != str("=", revision) { return false; }
            revision_claim(w.revisions, src[5..], revision, true).pending++;
        }
        w.index.insert(row, w.facts.len as i32); w.facts.push(PlanWikiFact { row });
        if starts_with(src, "Page:") {
            if role == "game identity" || role == "game identity unresolved" || role == "revision" {
                let head: i32& = w.identity_heads.get_or_insert(src, -1);
                w.facts[w.facts.len - 1].next_identity = head; head = (w.facts.len - 1) as i32;
            }
            if role == "game identity" && dst[0] != '=' { let count: i32& = w.identities.get_or_insert(src, 0); count++; }
            if role == "game identity unresolved" { w.held.get_or_insert(src, true); }
        }
    }
    var evidence_rest: const u8[:] = evidence;
    while evidence_rest.len > 0 {
        let row, tail, found = split_once(evidence_rest, '\n'); evidence_rest = tail;
        let fields = split(row, '\t'); if fields.len != 7 { return false; }
        let key = row[..fields[0].len + fields[1].len + fields[2].len + 2];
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
        let claim: PageRevision& = revision_claim(w.revisions, page, revision, false);
        if metadata && w.facts[index].evidence < 0 { claim.pending--; claim.witnessed = true; }
        w.evidence.push(PlanEvidence { page, revision, line, kind, w.facts[index].evidence });
        w.facts[index].evidence = (w.evidence.len - 1) as i32;
        if starts_with(fields[0], "Page:") && fields[1] == "game identity" && kind == PlanEvidenceKind.Unresolved {
            w.held.get_or_insert(fields[0], true);
        }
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
        let claim = revision_at(w, e.page);
        if claim.conflict { out.append(",\"revision_conflict\":true"); }
        if claim.pending > 0 { out.append(",\"revision_unverified\":true"); }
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
        let e = &w.evidence[cursor]; let claim = revision_at(w, e.page);
        if e.kind == PlanEvidenceKind.Unresolved || revision_held(claim) { return PlanEvidenceKind.Unresolved; }
        if e.kind == PlanEvidenceKind.Candidate || !claim.witnessed || (origin.len > 0 && e.page != origin) { result = PlanEvidenceKind.Candidate; }
        cursor = e.next;
    }
    return result;
}
fn plan_page_hold(w: PlanWiki&, page: u8[:]) -> bool {
    let identities = w.identities.get(page);
    return w.held.contains(page) || (identities && identities > 1) || (starts_with(page, "Page:") && revision_held(revision_at(w, page[5..])));
}

fn plan_write_page(out: u8[>..]&, w: PlanWiki&, entity: u8[:]) {
    if !starts_with(entity, "Page:") { return; }
    let claim = revision_at(w, entity[5..]); let revision = claim.observed;
    out.append(",\"page_revision\":");
    if revision > 0 && revision_verified(claim) { format(out, revision); } else { out.append("null"); }
    if claim.conflict { out.append(",\"page_revision_conflict\":true"); }
    if claim.pending > 0 { out.append(",\"page_revision_unverified\":true"); }
    if revision > 0 && !claim.witnessed && claim.pending == 0 { format(out, ",\"observed_revision\":", revision, ",\"page_revision_unconfirmed\":true"); }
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
struct PlanSeed { node: i32, fact: i32, count: i64 }

fn plan_revision_fact(row: u8[:]) -> bool {
    let source, relation, target, valid = plan_triple(row);
    return starts_with(source, "Page:") && relation == "revision";
}
fn plan_provenance(out: u8[>..]&, s: profiling::Snapshot&, w: PlanWiki&, fact: i32, side: u8[:], wiki_change: bool) {
    let row = s.records[fact]; let wiki = w.index.get(row);
    if !wiki_change && (!wiki || s.occurrences[fact] > w.facts[wiki].count) {
        out.append(",\"game_snapshot\":"); json::format_string(out, if side == "removed" { "old" } else { "new" });
    }
    if wiki {
        out.append(",\"wiki_evidence\":"); plan_write_evidence(out, w, wiki);
        let src, role, target, valid = plan_triple(row);
        let kind = if ends_with(role, "_unresolved") || ends_with(role, " unresolved") { PlanEvidenceKind.Unresolved } else { plan_edge_kind(w, wiki, if starts_with(src, "Page:") { src[5..] } else { "" }) };
        out.append(",\"edge_confidence\":"); json::format_string(out, plan_kind(kind));
    }
}
fn plan_collect_changes(s: profiling::Snapshot&, other: profiling::Snapshot&, roots: PlanSeed[>..]&, wiki_change: bool = false) -> PlanChanges {
    var totals = PlanChanges {}; var changed: i32[>..] = [];
    for row, i in s.records {
        if wiki_change && plan_revision_fact(row) { continue; }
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
        roots.push(PlanSeed { id, index, count });
    }
    return totals;
}
fn plan_changes(s: profiling::Snapshot&, other: profiling::Snapshot&, side: u8[:], roots: PlanSeed[>..]&, out: u8[>..]&, first: bool&, wiki: PlanWiki&, wiki_change: bool = false) -> PlanChanges {
    let at = roots.len; let totals = plan_collect_changes(s, other, roots, wiki_change);
    for seed in roots[at..] {
        let row = s.records[seed.fact]; let count = seed.count;
        if !first { out.push(','); } first = false;
        out.append("{\"side\":"); json::format_string(out, side);
        format(out, ",\"count\":", count, ","); plan_write_triple(out, row);
        if wiki_change { plan_provenance(out, s, wiki, seed.fact, side, true); }
        out.push('}');
    }
    return totals;
}
struct PlanPath { depth: i32 = -1, via: i32 = -1, fact: i32 = -1 }
struct PlanCandidates { total: i64 = 0, emitted: i64 = 0, depth_withheld: i64 = 0, limit_withheld: i64 = 0, chain_edges_withheld: i64 = 0 }
struct ReviewNode { id: i32, depth: i32, editorial: bool = false }
struct EditorialWitness { seed: i32, target: i32, mapping: i32 = -1, proof: i32[2] = [-1; 2], proofs: i32 = 0 }
struct ChainEdge { fact: i32, target: i32 }
const plan_max_hops = 12;
const plan_chain_fanout = 64;

// Only explicit relationship pairs from the game fact exporter have target-
// side editorial implications. A changed reference to a Stat/Mechanic is
// NOT a change to that Stat/Mechanic or to every unrelated user of it.
fn plan_recipient(src: u8[:], relation: u8[:], target: u8[:]) -> bool {
    if starts_with(target, "Skill:") {
        return (relation == "grants" && (starts_with(src, "Modifier:") || starts_with(src, "Passive:"))) ||
            (relation == "uses" && starts_with(src, "Monster:")) ||
            (starts_with(src, "Gem:") && (relation == "primary" || relation == "additional effect" || relation == "minion command"));
    }
    if starts_with(src, "Item:") {
        return (relation == "implicit" && starts_with(target, "Modifier:")) || (relation == "variant" && starts_with(target, "Gem:"));
    }
    if starts_with(src, "Recipe:") && relation == "reward" && starts_with(target, "Item:") { return true; }
    if starts_with(target, "Monster:") {
        return (starts_with(src, "Monster:") && relation == "spectre") ||
            (starts_with(src, "Area:") && contains(["boss", "monster", "weighted pack", "BossMonsters", "AdditionalMonsters"], relation));
    }
    return false;
}
fn plan_symbol_owner(src: u8[:], relation: u8[:], target: u8[:]) -> bool {
    return (relation == "declared_by" && starts_with(target, "Page:") && wiki_only_node(src) && !starts_with(src, "Page:")) ||
        (relation == "in_table" && starts_with(src, "CargoField:") && starts_with(target, "CargoTable:"));
}
fn plan_candidate_entity(text: u8[:], wiki_change: bool) -> bool {
    return if wiki_change { wiki_only_node(text) } else { plan_wiki_entity(text) };
}
fn plan_explicit_mapping(role: u8[:]) -> bool {
    return role == "game identity" || starts_with(role, "game dependency ");
}
fn plan_trigger_kind(s: profiling::Snapshot&, w: PlanWiki&, seed: PlanSeed, wiki_change: bool) -> PlanEvidenceKind {
    if !wiki_change { return PlanEvidenceKind.Direct; }
    let row = s.records[seed.fact];
    let src, relation, target, valid = plan_triple(row);
    if ends_with(relation, "_unresolved") || ends_with(relation, " unresolved") { return PlanEvidenceKind.Unresolved; }
    let indexed = w.index.get(row); if !indexed { return PlanEvidenceKind.Candidate; }
    return plan_edge_kind(w, indexed, if starts_with(src, "Page:") { src[5..] } else { "" });
}
fn plan_explicit_wiki(role: u8[:]) -> bool {
    return role == "calls function" || role == "passes parameter" || role == "uses parameter" || role == "reads_field" ||
        role == "writes_field" || role == "queries" || role == "requires" || role == "transcludes" || role == "declared_by" ||
        role == "aliases" || role == "in_table";
}

fn plan_chain_start(src: u8[:], role: u8[:], dst: u8[:]) -> bool {
    return (starts_with(src, "Item:") && ((role == "implicit" && starts_with(dst, "Modifier:")) || (role == "variant" && starts_with(dst, "Gem:")))) ||
        (starts_with(src, "Recipe:") && role == "reward" && starts_with(dst, "Item:"));
}
fn plan_chain_link(src: u8[:], role: u8[:], dst: u8[:]) -> bool {
    // All stages move between distinct typed domains. No cycles or
    // reverse traversal of unrelated gameplay dependencies are possible.
    return (starts_with(src, "Modifier:") && role == "grants" && starts_with(dst, "Skill:")) ||
        (starts_with(src, "Item:") && role == "variant" && starts_with(dst, "Gem:")) ||
        (starts_with(src, "Gem:") && starts_with(dst, "Skill:") && contains(["primary", "additional effect", "minion command"], role));
}
fn plan_recipient_pages(s: profiling::Snapshot&, w: PlanWiki&, paths: PlanPath[:], item: EditorialWitness, editorial: dictionary<i32, EditorialWitness>&, reviewed: dictionary<i32, bool>&) {
    if reviewed.contains(item.target) { return; }
    reviewed.insert(item.target, true);
    s.graph.each(item.target, true) { e =>
        if starts_with(s.names[e.src], "Page:") && (paths[e.src].depth < 0 || paths[e.src].depth > plan_max_hops) {
            let row = s.records[e.element]; let page, role, target, valid = plan_triple(row);
            if w.index.contains(row) && plan_explicit_mapping(role) {
                var mapped = item; mapped.mapping = e.element;
                let prior: EditorialWitness& = editorial.get_or_insert(e.src, mapped);
                if prior.seed == item.seed && prior.target == item.target && compare(row, s.records[prior.mapping]) < 0 { prior.mapping = e.element; }
            }
        }
    };
}
// Select a stable bounded prefix of real, unchanged, same-side game
// edges. Keep exact omission counts without allocating a list of the full
// high-degree neighborhood; at most 64 candidate proof edges per expansion.
fn plan_chain_edges(s: profiling::Snapshot&, other: profiling::Snapshot&, w: PlanWiki&, node: i32, out: ChainEdge[..plan_chain_fanout]&) -> i64 {
    out.clear(); var total: i64 = 0;
    fn consider(e: profiling::Edge) {
        let row = s.records[e.element]; let src, role, target, valid = plan_triple(row);
        if !plan_chain_link(src, role, target) { return; }
        let count = other.counts.get(row); if !count || count != s.occurrences[e.element] { return; }
        let overlay = w.index.get(row); if overlay && w.facts[overlay].count >= count { return; }
        total++;
        let edge = ChainEdge { e.element, e.dst };
        if out.len < plan_chain_fanout { out.push(edge); }
        else {
            var worst = 0;
            for i in 1..out.len { if compare(s.records[out[worst].fact], s.records[out[i].fact]) < 0 { worst = i; } }
            if compare(row, s.records[out[worst].fact]) < 0 { out[worst] = edge; }
        }
    }
    s.graph.each(node, false) { e => consider(e); };
    sort(out[..]) { a, b => compare(s.records[a.fact], s.records[b.fact]) < 0 };
    return total - out.len;
}
fn plan_chain_reviews(s: profiling::Snapshot&, other: profiling::Snapshot&, w: PlanWiki&, roots: PlanSeed[:], paths: PlanPath[:], editorial: dictionary<i32, EditorialWitness>&, reviewed: dictionary<i32, bool>&) -> i64 {
    var queue: EditorialWitness[>..] = []; var seen = dictionary<i32, bool> {};
    for seed, at in roots {
        let src, role, dst, valid = plan_triple(s.records[seed.fact]);
        if !plan_chain_start(src, role, dst) { continue; }
        let node = s.nodes.get(dst); guard node else { continue; }
        if seen.contains(node) { continue; }
        seen.insert(node, true); queue.push(EditorialWitness { seed: at as i32, target: node });
    }
    var cursor = 0; var withheld: i64 = 0;
    while cursor < queue.len {
        let item = queue[cursor]; cursor++;
        if item.proofs >= item.proof.len { continue; }
        var edges: ChainEdge[..plan_chain_fanout] = [];
        withheld += plan_chain_edges(s, other, w, item.target, edges);
        for edge in edges {
            if seen.contains(edge.target) { continue; }
            seen.insert(edge.target, true);
            var next = item; next.target = edge.target; next.proof[item.proofs] = edge.fact; next.proofs++;
            plan_recipient_pages(s, w, paths, next, editorial, reviewed);
            if next.proofs < next.proof.len { queue.push(next); }
        }
    }
    return withheld;
}

// Pick one shortest causal witness per side. Editorial target reviews are
// a separate, bounded branch: no propagation through unrelated consumers
// of the acquired/granted entity, and no union across patch sides.
struct PlanWitness {
    id:     i32, root: i32, trigger: PlanSeed, hops: i32, kind: PlanEvidenceKind,
    reason: const u8[:], relationship: const u8[:], editorial: bool = false,
    proof:  i32[2]                                                  = [-1; 2], proofs: i32 = 0, path: i32[plan_max_hops] = [-1; plan_max_hops], path_len: i32 = 0,
}
fn plan_visit_candidates<F>(s: profiling::Snapshot&, other: profiling::Snapshot&, w: PlanWiki&, roots: PlanSeed[:], limit: i64, wiki_change: bool = false, extra: dictionary<const u8[:], i32>? = null) -> PlanCandidates {
    var totals = PlanCandidates {};
    if roots.len == 0 { return totals; }
    var paths:      PlanPath[>..]   = []; paths.resize(s.names.len, PlanPath {});
    var queue:      i32[>..]        = [];
    var candidates: ReviewNode[>..] = [];
    for seed, at in roots {
        if paths[seed.node].depth < 0 {
            paths[seed.node] = PlanPath { 0, -1, at as i32 }; queue.push(seed.node);
            if plan_candidate_entity(s.names[seed.node], wiki_change) || (extra && extra.contains(s.names[seed.node])) { candidates.push(ReviewNode { seed.node, 0 }); }
        } else if wiki_change {
            // If several changed facts share the root, surface uncertainty
            // rather than selecting a stronger but misleading trigger.
            let prior = plan_trigger_kind(s, w, roots[paths[seed.node].fact], true);
            let current = plan_trigger_kind(s, w, seed, true);
            if (current == PlanEvidenceKind.Unresolved && prior != current) || (current == PlanEvidenceKind.Candidate && prior == PlanEvidenceKind.Direct) {
                paths[seed.node].fact = at as i32;
            }
        }
    }
    var i = 0;
    while i < queue.len {
        let current = queue[i]; i++;
        let depth = paths[current].depth;
        s.graph.each(current, true) { e =>
            if paths[e.src].depth < 0 {
                paths[e.src] = PlanPath { depth + 1, current, e.element };
                queue.push(e.src);
                if plan_candidate_entity(s.names[e.src], wiki_change) || (extra && extra.contains(s.names[e.src])) { candidates.push(ReviewNode { e.src, depth + 1 }); }
            } else if paths[e.src].depth == depth + 1 {
                let edge = s.records[e.element]; let prior_edge = s.records[paths[e.src].fact];
                var prefer = compare(edge, prior_edge) < 0;
                if depth == 0 && starts_with(s.names[e.src], "Page:") {
                    let src, role, dst, valid = plan_triple(edge);
                    let before, prior_role, previous, ok = plan_triple(prior_edge);
                    let exact = w.index.get(edge); let prior = w.index.get(prior_edge);
                    let is_explicit = if wiki_change { plan_explicit_wiki(role) } else { plan_explicit_mapping(role) };
                    let prior_explicit = if wiki_change { plan_explicit_wiki(prior_role) } else { plan_explicit_mapping(prior_role) };
                    let direct = exact && is_explicit && plan_edge_kind(w, exact, src[5..]) == PlanEvidenceKind.Direct;
                    let was_direct = prior && prior_explicit && plan_edge_kind(w, prior, src[5..]) == PlanEvidenceKind.Direct;
                    if direct != was_direct { prefer = direct; }
                }
                if prefer { paths[e.src] = PlanPath { depth + 1, current, e.element }; }
            }
        };
    }
    var editorial = dictionary<i32, EditorialWitness> {};
    var reviewed_targets = dictionary<i32, bool> {};
    for seed, at in roots {
        let src, relation, target, valid = plan_triple(s.records[seed.fact]);
        if !(if wiki_change { plan_symbol_owner(src, relation, target) } else { plan_recipient(src, relation, target) }) { continue; }
        let node = s.nodes.get(target); guard node else { continue; }
        if wiki_change {
            if paths[node].depth < 0 || paths[node].depth > plan_max_hops {
                editorial.get_or_insert(node, EditorialWitness { seed: at as i32, target: node });
            }
        } else {
            plan_recipient_pages(s, w, paths, EditorialWitness { seed: at as i32, target: node }, editorial, reviewed_targets);
        }
    }
    if !wiki_change { totals.chain_edges_withheld = plan_chain_reviews(s, other, w, roots, paths, editorial, reviewed_targets); }
    // A very distant causal path should not hide a local editorial witness.
    // Replace only the candidate listing, never the BFS predecessor tree.
    for &candidate in candidates {
        let witness = editorial.get(candidate.id);
        if witness { candidate.editorial = true; candidate.depth = witness.proofs + (if witness.mapping < 0 { 0 } else { 1 }); }
    }
    editorial.each() { id, witness =>
        if paths[id].depth < 0 { candidates.push(ReviewNode { id, witness.proofs + (if witness.mapping < 0 { 0 } else { 1 }), true }); }
    };
    sort(candidates) { a, b => if a.depth != b.depth { a.depth < b.depth } else if a.editorial != b.editorial { !a.editorial } else { compare(s.names[a.id], s.names[b.id]) < 0 } };
    totals.total = candidates.len;
    for candidate in candidates {
        let id = candidate.id; let hops = candidate.depth;
        if hops > plan_max_hops { totals.depth_withheld++; continue; }
        if totals.emitted >= limit { totals.limit_withheld++; continue; }
        totals.emitted++;
        let entity = s.names[id];
        var root = id; var unresolved = plan_page_hold(w, entity); var all_direct = true;
        var seed_index: i32    = -1; var mapping: i32 = -1;
        var proof:      i32[2] = [-1; 2]; var proofs: i32 = 0;
        if candidate.editorial {
            let item = editorial.get(id); guard item else { abort("missing editorial witness"); }
            root = item.target; seed_index = item.seed; mapping = item.mapping; proof = item.proof; proofs = item.proofs;
            if mapping >= 0 {
                let observation = w.index.get(s.records[mapping]);
                if observation && plan_edge_kind(w, observation, entity[5..]) == PlanEvidenceKind.Unresolved { unresolved = true; }
            }
        } else {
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
            seed_index = paths[root].fact;
        }
        let trigger = roots[seed_index];
        let trigger_kind = plan_trigger_kind(s, w, trigger, wiki_change);
        if trigger_kind == PlanEvidenceKind.Unresolved || plan_page_hold(w, s.names[root]) { unresolved = true; }
        let changed_role = if candidate.editorial { "" } else if hops == 0 { "" } else {
            let src, role, dst, ok = plan_triple(s.records[paths[id].fact]); role
        };
        let explicit = !candidate.editorial && all_direct && trigger_kind == PlanEvidenceKind.Direct &&
            (if wiki_change { hops == 0 || (hops == 1 && plan_explicit_wiki(changed_role)) } else { starts_with(entity, "Page:") && hops == 1 && plan_explicit_mapping(changed_role) });
        let confidence = if unresolved { "unresolved" } else if explicit { "direct" } else { "candidate" };
        let reason = if candidate.editorial { if wiki_change { "declared_symbol_owner_review" } else if proofs > 0 { "derived_relationship_target_review" } else { "relationship_target_review" } } else if unresolved { "held_or_ambiguous_evidence" } else if wiki_change && hops == 0 { "changed_wiki_fact" } else if explicit { if wiki_change { "explicit_wiki_dependency" } else { "explicit_identity_or_dependency" } } else { "reverse_dependency_witness" };
        var path: i32[plan_max_hops] = [-1; plan_max_hops]; var path_len: i32 = 0;
        if candidate.editorial {
            if mapping >= 0 { path[0] = mapping; path_len = 1; }
        } else {
            var node = id;
            while paths[node].via >= 0 {
                let p = paths[node]; path[path_len] = p.fact; path_len++; node = p.via;
            }
        }
        let relationship = if candidate.editorial { "target_review" } else if explicit && !wiki_change && changed_role == "game identity" { "identity_observation" } else if explicit && wiki_change && hops == 0 { "semantic_fact_observation" } else if explicit { "explicit_dependency" } else { "indirect_or_candidate" };
        F(PlanWitness { id: id, root: root, trigger: trigger, hops: hops, kind: if unresolved { PlanEvidenceKind.Unresolved } else if explicit { PlanEvidenceKind.Direct } else { PlanEvidenceKind.Candidate },
            reason: reason, relationship: relationship, editorial: candidate.editorial, proof: proof, proofs: proofs, path: path, path_len: path_len });
    }
    return totals;
}

fn plan_candidates(s: profiling::Snapshot&, other: profiling::Snapshot&, w: PlanWiki&, roots: PlanSeed[:], side: u8[:], limit: i64, out: u8[>..]&, first: bool&, wiki_change: bool = false) -> PlanCandidates {
    return plan_visit_candidates(s, other, w, roots, limit, wiki_change) { c =>
        let entity = s.names[c.id]; let trigger = c.trigger;
        if !first { out.push(','); } first = false;
        out.append("{\"side\":"); json::format_string(out, side);
        out.append(",\"entity\":"); json::format_string(out, entity);
        out.append(",\"changed_source\":"); json::format_string(out, s.names[trigger.node]);
        format(out, ",\"hops\":", c.hops, ",\"confidence\":"); json::format_string(out, plan_kind(c.kind));
        out.append(",\"reason\":"); json::format_string(out, c.reason);
        out.append(",\"relationship\":"); json::format_string(out, c.relationship);
        plan_write_page(out, w, entity);
        if c.editorial {
            out.append(",\"impact_seed\":"); json::format_string(out, s.names[c.root]);
            if c.kind == PlanEvidenceKind.Unresolved { out.append(",\"review_hold\":\"held_or_ambiguous_evidence\""); }
        }
        out.append(",\"trigger\":{"); format(out, "\"count\":", trigger.count, ","); plan_write_triple(out, s.records[trigger.fact]); plan_provenance(out, s, w, trigger.fact, side, wiki_change); out.push('}');
        if c.proofs > 0 {
            out.append(",\"relationship_proof\":[");
            for index in c.proofs {
                if index > 0 { out.push(','); }
                out.push('{'); plan_write_triple(out, s.records[c.proof[index]]); plan_provenance(out, s, w, c.proof[index], side, false);
                out.append(",\"unchanged_across_inputs\":true}");
            }
            out.push(']');
        }
        out.append(",\"disposition\":\"review_only\",\"witness\":[");
        for i in c.path_len {
            if i > 0 { out.push(','); }
            let fact = c.path[i]; out.push('{'); plan_write_triple(out, s.records[fact]); plan_provenance(out, s, w, fact, side, wiki_change); out.push('}');
        }
        out.append("]}");
    };
}

fn plan_report_counts(a: PlanCandidates, b: PlanCandidates, out: u8[>..]&) {
    let omitted = a.limit_withheld + b.limit_withheld; let deep = a.depth_withheld + b.depth_withheld; let chain = a.chain_edges_withheld + b.chain_edges_withheld;
    format(out, "],\"candidate_counts\":{\"total\":", a.total + b.total, ",\"emitted\":", a.emitted + b.emitted,
        ",\"withheld_by_limit\":", omitted, ",\"withheld_by_depth\":", deep, ",\"complete\":", if omitted == 0 && deep == 0 && chain == 0 { "true" } else { "false" },
        ",\"unit\":\"entity_side_pairs\",\"removed_total\":", a.total, ",\"removed_emitted\":", a.emitted, ",\"added_total\":", b.total, ",\"added_emitted\":", b.emitted, ",\"chain_fanout_limit\":", plan_chain_fanout, ",\"max_chain_proof_hops\":2",
        ",\"withheld_chain_edges\":", chain, ",\"total_is_lower_bound\":", if chain > 0 { "true" } else { "false" }, "}");
}
fn plan_write_holds(wiki: PlanWiki&, limit: i64, out: u8[>..]&, counts_name: u8[:] = "hold_counts") {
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
    out.append("],"); json::format_key(out, counts_name);
    format(out, "{\"total\":", holds, ",\"emitted\":", shown, ",\"withheld\":", holds - shown, "}");
}

fn plan_patch(old_facts: u8[:], new_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if limit < 0 || !plan_game(old_facts) || !plan_game(new_facts) { return false; }
    var wiki = PlanWiki {};
    if !plan_load_wiki(wiki, wiki_facts, evidence) { return false; }
    var old_graph = profiling::Graph {}; var new_graph = profiling::Graph {};
    var old = profiling::Snapshot { old_graph }; var now = profiling::Snapshot { new_graph };
    if !old.load_facts(old_facts, wiki_facts) || !now.load_facts(new_facts, wiki_facts) { return false; }
    // Both sides use exactly the same overlay, so its counts cancel.
    var removed: PlanSeed[>..] = []; var added: PlanSeed[>..] = [];
    out.append("{\"schema\":1,\"policy\":\"review_only\",\"coverage\":\"provided_facts_only\",\"max_witness_hops\":");
    format(out, plan_max_hops, ",\"candidate_limit\":", limit, ",\"changed_facts\":[");
    var first = true;
    let before = plan_changes(old, now, "removed", removed, out, first, wiki);
    let after = plan_changes(now, old, "added", added, out, first, wiki);
    format(out, "],\"change_counts\":{\"removed_records\":", before.records, ",\"removed_occurrences\":", before.occurrences,
        ",\"added_records\":", after.records, ",\"added_occurrences\":", after.occurrences, "},\"review_candidates\":[");
    first = true;
    let a = plan_candidates(old, now, wiki, removed, "removed", limit, out, first);
    let b = plan_candidates(now, old, wiki, added, "added", limit - a.emitted, out, first);
    plan_report_counts(a, b, out);
    out.append(",\"wiki_holds\":["); plan_write_holds(wiki, limit, out);
    out.append(",\"witness_policy\":\"one_shortest_causal_path_or_bounded_target_mapping_per_entity_per_side_not_exhaustive\",\"render_status\":\"not_evaluated\"}\n");
    return true;
}

fn plan_symbol_declaration(src: u8[:], role: u8[:], target: u8[:]) -> bool {
    return role == "declared_by" && starts_with(target, "Page:") &&
        (starts_with(src, "LuaFunction:") || starts_with(src, "TemplateParam:") || starts_with(src, "CargoField:"));
}
fn plan_symbol_reference(role: u8[:], symbol: u8[:]) -> bool {
    return if starts_with(symbol, "LuaFunction:") { role == "calls function" }
        else if starts_with(symbol, "TemplateParam:") { role == "passes parameter" || role == "uses parameter" }
        else if starts_with(symbol, "CargoField:") { role == "reads_field" || role == "writes_field" } else { false };
}
struct SurvivingReference { fact: i32, witnessed: bool }
fn plan_surviving_refs(old: profiling::Snapshot&, now: profiling::Snapshot&, previous: PlanWiki&, current: PlanWiki&, removed: PlanSeed[:], limit: i64, out: u8[>..]&) {
    var seen = dictionary<i32, bool> {};
    var total: i64 = 0; var emitted: i64 = 0; var unconfirmed: i64 = 0; var missing_evidence: i64 = 0; var limited: i64 = 0;
    out.append(",\"surviving_reference_reviews\":[");
    for seed in removed {
        let row = old.records[seed.fact]; let symbol, role, owner, valid = plan_triple(row);
        if !plan_symbol_declaration(symbol, role, owner) { continue; }
        let declaration = previous.index.get(row);
        if !declaration || plan_edge_kind(previous, declaration, owner[5..]) != PlanEvidenceKind.Direct || plan_page_hold(previous, owner) {
            unconfirmed++; continue;
        }
        let node = now.nodes.get(symbol); guard node else { continue; }
        if seen.contains(node) { continue; }
        seen.insert(node, true);
        var declared = false;
        now.graph.each(node, false) { e =>
            let src, relation, dst, ok = plan_triple(now.records[e.element]);
            if plan_symbol_declaration(src, relation, dst) { declared = true; }
        };
        // A moved, weakly observed, or ambiguously witnessed declaration
        // is not evidence that the symbol disappeared in the new input.
        if declared { continue; }
        var references = dictionary<i32, SurvivingReference> {};
        now.graph.each(node, true) { e =>
            let ref = now.records[e.element]; let page, relation, dst, ok = plan_triple(ref);
            if starts_with(page, "Page:") && plan_symbol_reference(relation, dst) && old.counts.contains(ref) {
                let observation = current.index.get(ref);
                let witnessed = observation && current.facts[observation].evidence >= 0;
                let candidate: SurvivingReference& = references.get_or_insert(e.src, SurvivingReference { e.element, witnessed });
                if (witnessed && !candidate.witnessed) || (witnessed == candidate.witnessed && compare(ref, now.records[candidate.fact]) < 0) {
                    candidate.fact = e.element; candidate.witnessed = witnessed;
                }
            }
        };
        var callers: i32[>..] = [];
        references.each() { page, ref => callers.push(page); };
        sort(callers) { a, b => compare(now.names[a], now.names[b]) < 0 };
        let owner_title = owner[5..]; let old_rev = revision_at(previous, owner_title).observed;
        let claim = revision_at(current, owner_title); let new_rev = claim.observed;
        let owner_confirmed = revision_verified(claim);
        let unchanged_revision = owner_confirmed && old_rev > 0 && new_rev > 0 && old_rev == new_rev;
        let owner_state = if unchanged_revision { "same_revision_observation_gap" } else if owner_confirmed { "confirmed_revision" } else if new_rev > 0 || now.nodes.contains(owner) { "unconfirmed_observation" } else { "not_observed" };
        for page in callers {
            total++;
            let review = references.get(page); guard review else { abort("missing surviving reference"); }
            if !review.witnessed { missing_evidence++; continue; }
            if emitted >= limit { limited++; continue; }
            let name = now.names[page];
            let observation = current.index.get(now.records[review.fact]); guard observation else { abort("missing reference observation"); }
            let unresolved = unchanged_revision || plan_page_hold(current, owner) || plan_page_hold(current, name) ||
                plan_edge_kind(current, observation, name[5..]) == PlanEvidenceKind.Unresolved;
            if emitted > 0 { out.push(','); } emitted++;
            out.append("{\"reason\":\"still_references_removed_symbol\",\"disposition\":\"review_only\",\"declaration_status\":\"not_observed_in_new_input_not_global_deletion\",\"entity\":");
            json::format_string(out, name); out.append(",\"symbol\":"); json::format_string(out, symbol);
            out.append(",\"confidence\":"); json::format_string(out, if unresolved { "unresolved" } else { "candidate" });
            out.append(",\"new_owner_coverage\":"); json::format_string(out, owner_state);
            out.append(",\"new_owner_revision\":");
            if owner_confirmed && new_rev > 0 { format(out, new_rev); } else { out.append("null"); }
            plan_write_page(out, current, name);
            out.append(",\"old_declaration\":{"); plan_write_triple(out, row); plan_provenance(out, old, previous, seed.fact, "removed", true);
            out.append("},\"new_reference\":{"); plan_write_triple(out, now.records[review.fact]); plan_provenance(out, now, current, review.fact, "added", true); out.append("}}");
        }
    }
    format(out, "],\"surviving_reference_counts\":{\"unit\":\"page_symbol_pairs\",\"total\":", total, ",\"emitted\":", emitted,
        ",\"withheld_by_limit\":", limited, ",\"withheld_by_missing_evidence\":", missing_evidence, ",\"unconfirmed_old_declaration_facts\":", unconfirmed,
        ",\"complete\":", if limited == 0 && missing_evidence == 0 && unconfirmed == 0 { "true" } else { "false" }, "}");
}

// The input revisions are independent observations. Revision metadata is
// required to certify evidence but is never a semantic change seed.
fn plan_wiki_change(old_wiki: u8[:], old_evidence: u8[:], new_wiki: u8[:], new_evidence: u8[:], limit: i64, out: u8[>..]&) -> bool {
    if limit < 0 || old_wiki.len == 0 || new_wiki.len == 0 { return false; }
    var old_sources = PlanWiki {}; var new_sources = PlanWiki {};
    if !plan_load_wiki(old_sources, old_wiki, old_evidence) || !plan_load_wiki(new_sources, new_wiki, new_evidence) { return false; }
    var old_graph = profiling::Graph {}; var new_graph = profiling::Graph {};
    var old = profiling::Snapshot { old_graph }; var now = profiling::Snapshot { new_graph };
    if !old.load_facts(old_wiki) || !now.load_facts(new_wiki) { return false; }
    var removed: PlanSeed[>..] = []; var added: PlanSeed[>..] = [];
    out.append("{\"schema\":1,\"scope\":\"wiki_change\",\"policy\":\"review_only\",\"coverage\":\"provided_facts_only\",\"max_witness_hops\":");
    format(out, plan_max_hops, ",\"candidate_limit\":", limit, ",\"changed_facts\":[");
    var first = true;
    let before = plan_changes(old, now, "removed", removed, out, first, old_sources, true);
    let after = plan_changes(now, old, "added", added, out, first, new_sources, true);
    format(out, "],\"change_counts\":{\"removed_records\":", before.records, ",\"removed_occurrences\":", before.occurrences,
        ",\"added_records\":", after.records, ",\"added_occurrences\":", after.occurrences, "},\"review_candidates\":[");
    first = true;
    let a = plan_candidates(old, now, old_sources, removed, "removed", limit, out, first, true);
    let b = plan_candidates(now, old, new_sources, added, "added", limit - a.emitted, out, first, true);
    plan_report_counts(a, b, out);
    plan_surviving_refs(old, now, old_sources, new_sources, removed, limit - a.emitted - b.emitted, out);
    out.append(",\"old_wiki_holds\":["); plan_write_holds(old_sources, limit, out, "old_hold_counts");
    out.append(",\"new_wiki_holds\":["); plan_write_holds(new_sources, limit, out, "new_hold_counts");
    out.append(",\"witness_policy\":\"one_shortest_causal_path_or_bounded_target_mapping_per_entity_per_side_not_exhaustive\",\"render_status\":\"not_evaluated\"}\n");
    return true;
}
