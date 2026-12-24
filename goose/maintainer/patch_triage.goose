namespace maintainer;
import .patch_plan;
import profiling;
import source;
import dictionary;
import json;
import std;

// The same typed delta and traversal as the full patch report. The compact
// packet shares groups, preserves side-specific witnesses and never promotes
// a missing/omitted target into a deletion or edit instruction.
struct TriageCapture {
    old_build:   const u8[:], new_build: const u8[:], old_sha256: const u8[:], new_sha256: const u8[:],
    wiki_sha256: const u8[:], evidence_sha256: const u8[:], generation_sha256: const u8[:] = "",
}
struct TriageGroup {
    key: const u8[:], old_first: i32, old_count: i32, new_first: i32, new_count: i32, old_occurrences: i64, new_occurrences: i64,
}
struct TriageReview { entity: const u8[:], old: i32 = -1, new: i32 = -1, old_binding: i32 = -1, new_binding: i32 = -1 }
struct TriageCounts {
    groups: i64 = 0, reviews: i64 = 0, summaries: i64 = 0, group_rows: i64 = 0, group_bytes: i64 = 0, review_rows: i64 = 0, review_bytes: i64 = 0,
}
fn triage_key(row: u8[:]) -> const u8[:] {
    return row[..rfind(row, "\t")];
}
fn triage_groups(old: profiling::Snapshot&, now: profiling::Snapshot&, removed: PlanSeed[:], added: PlanSeed[:], groups: TriageGroup[>..]&) {
    var a = 0; var b = 0;
    while a < removed.len || b < added.len {
        let ak = if a < removed.len { triage_key(old.records[removed[a].fact]) } else { "" };
        let bk = if b < added.len { triage_key(now.records[added[b].fact]) } else { "" };
        let key = if bk.len == 0 || (ak.len > 0 && compare(ak, bk) <= 0) { ak } else { bk };
        let aa = a; let bb = b; var old_count = 0; var new_count = 0;
        while a < removed.len && triage_key(old.records[removed[a].fact]) == key { old_count += removed[a].count; a++; }
        while b < added.len && triage_key(now.records[added[b].fact]) == key { new_count += added[b].count; b++; }
        groups.push(TriageGroup { key, aa as i32, (a - aa) as i32, bb as i32, (b - bb) as i32, old_count, new_count });
    }
}
fn triage_write_group(out: u8[>..]&, group: TriageGroup, id: i64, old: profiling::Snapshot&, now: profiling::Snapshot&,
                      removed: PlanSeed[:], added: PlanSeed[:], summary: bool, max_bytes: i64) -> bool {
    let src, role, valid = split_once(group.key, '\t');
    format(out, "{\"id\":", id, ",\"source\":"); json::format_string(out, src); context_field(out, "relation", role);
    format(out, ",\"removed_records\":", group.old_count, ",\"removed_occurrences\":", group.old_occurrences,
        ",\"added_records\":", group.new_count, ",\"added_occurrences\":", group.new_occurrences);
    context_field(out, "target_detail", if summary { "omitted_byte_budget" } else { "complete" });
    if summary { out.append(",\"removed\":null,\"added\":null}"); return out.len <= max_bytes; }
    out.append(",\"removed\":[");
    for seed, i in removed[group.old_first..group.old_first + group.old_count] {
        if i > 0 { out.push(','); }
        let _, _, target, ok = plan_triple(old.records[seed.fact]);
        out.append("{\"target\":"); json::format_string(out, target); format(out, ",\"count\":", seed.count, "}");
        if out.len > max_bytes { return false; }
    }
    out.append("],\"added\":[");
    for seed, i in added[group.new_first..group.new_first + group.new_count] {
        if i > 0 { out.push(','); }
        let _, _, target, ok = plan_triple(now.records[seed.fact]);
        out.append("{\"target\":"); json::format_string(out, target); format(out, ",\"count\":", seed.count, "}");
        if out.len > max_bytes { return false; }
    }
    out.append("]}"); return out.len <= max_bytes;
}
fn triage_edge(out: u8[>..]&, s: profiling::Snapshot&, w: PlanWiki&, fact: i32) {
    let row = s.records[fact]; let src, role, target, valid = plan_triple(row);
    plan_write_triple(out, row); let wiki = w.index.get(row);
    let wiki_count = if wiki { w.facts[wiki].count } else { 0 };
    format(out, ",\"game_occurrences\":", s.occurrences[fact] - wiki_count, ",\"wiki_occurrences\":", wiki_count);
    if wiki {
        let kind = if ends_with(role, "_unresolved") || ends_with(role, " unresolved") { PlanEvidenceKind.Unresolved }
            else { plan_edge_kind(w, wiki, if starts_with(src, "Page:") { src[5..] } else { "" }) };
        context_field(out, "edge_confidence", plan_kind(kind));
        var cursor = w.facts[wiki].evidence; var witnesses = 0;
        let sample = cursor;
        while cursor >= 0 { witnesses++; cursor = w.evidence[cursor].next; }
        format(out, ",\"wiki_witness_count\":", witnesses, ",\"wiki_example\":");
        if sample < 0 { out.append("null"); }
        else {
            let e = w.evidence[sample]; out.append("{\"page\":"); json::format_string(out, e.page);
            format(out, ",\"revision\":", e.revision, ",\"line\":", e.line); context_field(out, "confidence", plan_kind(e.kind));
            out.push('}');
        }
    }
}
fn triage_variant(out: u8[>..]&, audit: VariantAudit&, b: VariantBinding) {
    out.append(",\"variant_binding\":{\"status\":\"review_unique_same_variant\"");
    context_field(out, "page", b.page); format(out, ",\"pageid\":", b.pageid, ",\"revision\":", b.revision);
    context_field(out, "content_sha256", b.content_sha256); context_field(out, "metadata_id", b.metadata);
    context_field(out, "skill_id", b.skill); context_field(out, "class_id", b.game_class);
    context_field(out, "entity", str("Gem:", b.new_key)); context_field(out, "old_draft_sha256", audit.old.sha256);
    context_field(out, "new_draft_sha256", audit.now.sha256);
    format(out, ",\"old_count\":", b.old_count, ",\"new_count\":", b.new_count, ",\"metadata_line\":", b.metadata_line,
        ",\"skill_line\":", b.skill_line, ",\"class_line\":", b.class_line, "}");
}
fn triage_side(out: u8[>..]&, s: profiling::Snapshot&, w: PlanWiki&, c: PlanWitness, group: i64, side: u8[:], audit: VariantAudit?, binding: i32) {
    out.append("{\"side\":"); json::format_string(out, side); format(out, ",\"group_id\":", group, ",\"hops\":", c.hops);
    context_field(out, "confidence", plan_kind(c.kind)); context_field(out, "reason", c.reason); context_field(out, "relationship", c.relationship);
    out.append(",\"trigger\":{"); format(out, "\"count\":", c.trigger.count, ","); triage_edge(out, s, w, c.trigger.fact); out.push('}');
    if c.editorial { context_field(out, "impact_seed", s.names[c.root]); }
    out.append(",\"witness\":[");
    for i in c.path_len {
        if i > 0 { out.push(','); }
        out.push('{'); triage_edge(out, s, w, c.path[i]); out.push('}');
    }
    out.append("],\"relationship_proof\":[");
    for i in c.proofs {
        if i > 0 { out.push(','); }
        out.push('{'); triage_edge(out, s, w, c.proof[i]); out.append(",\"unchanged_across_inputs\":true}");
    }
    out.push(']'); if audit && binding >= 0 { triage_variant(out, audit, audit.bindings[binding]); } out.push('}');
}
fn triage_grade(r: TriageReview, a: PlanWitness[:], b: PlanWitness[:]) -> i64 {
    if (r.old >= 0 && a[r.old].kind == PlanEvidenceKind.Unresolved) || (r.new >= 0 && b[r.new].kind == PlanEvidenceKind.Unresolved) { return 1; }
    if (r.old < 0 || a[r.old].kind == PlanEvidenceKind.Direct) && (r.new < 0 || b[r.new].kind == PlanEvidenceKind.Direct) { return 0; }
    if !plan_wiki_entity(r.entity) { return 3; }
    return 2;
}
fn triage_hops(r: TriageReview, a: PlanWitness[:], b: PlanWitness[:]) -> i64 {
    return min(if r.old >= 0 { a[r.old].hops as i64 } else { 100 }, if r.new >= 0 { b[r.new].hops as i64 } else { 100 });
}
fn triage_footer(out: u8[>..]&, groups: i64, reviews: i64, before: PlanChanges, after: PlanChanges, a: PlanCandidates, b: PlanCandidates, c: TriageCounts) {
    format(out, "],\"coverage\":{\"delta_groups\":", groups, ",\"changed_records\":", before.records + after.records,
        ",\"changed_occurrences\":", before.occurrences + after.occurrences, ",\"removed_records\":", before.records,
        ",\"removed_occurrences\":", before.occurrences, ",\"added_records\":", after.records, ",\"added_occurrences\":", after.occurrences,
        ",\"review_entities\":", reviews, ",\"included_groups\":", c.groups, ",\"included_reviews\":", c.reviews,
        ",\"group_detail_summaries\":", c.summaries, ",\"groups_omitted_row_budget\":", c.group_rows,
        ",\"groups_omitted_byte_budget\":", c.group_bytes, ",\"reviews_omitted_row_budget\":", c.review_rows,
        ",\"reviews_omitted_byte_budget\":", c.review_bytes, ",\"withheld_by_depth\":", a.depth_withheld + b.depth_withheld,
        ",\"withheld_chain_edges\":", a.chain_edges_withheld + b.chain_edges_withheld,
        ",\"review_total_is_lower_bound\":", if a.depth_withheld + b.depth_withheld + a.chain_edges_withheld + b.chain_edges_withheld > 0 { "true" } else { "false" }, "}}\n");
}
fn triage_input(text: u8[:]) -> bool {
    if text.len > max_fact_bytes { return false; }
    var rest: const u8[:] = text; var rows = 0;
    while rest.len > 0 {
        let row, tail, more = split_once(rest, '\n'); rest = tail; rows++;
        if !more || row.len > max_row_bytes || rows > max_fact_rows { return false; }
    }
    return true;
}
fn triage_build_label(label: u8[:]) -> bool {
    if label.len == 0 || label.len > 128 { return false; }
    for c in label { if c < 32 || c > 126 { return false; } }
    return true;
}

// A binding is not a graph edge. Reconcile the raw-source reviewer with the
// exact both-build graph identity and supplied wiki citations before allowing
// the existing traversal to reach the held article through the candidate.
fn triage_cites(w: PlanWiki&, row: u8[:], b: VariantBinding, line: i64, kind: PlanEvidenceKind) -> bool {
    let found = w.index.get(row); if !found { return false; }
    if kind == PlanEvidenceKind.Direct && plan_edge_kind(w, found, b.page) != kind { return false; }
    var cursor = w.facts[found].evidence;
    while cursor >= 0 {
        let e = w.evidence[cursor]; if e.page == b.page && e.revision == b.revision && e.kind == kind && (line < 0 || e.line == line) { return true; }
        cursor = e.next;
    }
    return false;
}
fn triage_binding_page(w: PlanWiki&, b: VariantBinding) -> bool {
    let page = str("Page:", b.page); let claim = revision_at(w, b.page);
    if claim.observed != b.revision || !revision_verified(claim) || w.identities.contains(page) { return false; }
    let head = w.identity_heads.get(page); var cursor = if head { head } else { -1 }; var missing = false;
    while cursor >= 0 {
        let row = w.facts[cursor].row; let _, role, target, ok = plan_triple(row);
        if role == "game identity unresolved" {
            if target != "=missing or invalid explicit gem_effect_id" || !triage_cites(w, row, b, -1, PlanEvidenceKind.Unresolved) { return false; }
            missing = true;
        } else if role != "revision" { return false; }
        cursor = w.facts[cursor].next_identity;
    }
    return missing && triage_cites(w, str(page, "\tgame dependency skill_id\tSkill:", b.skill), b, b.skill_line, PlanEvidenceKind.Direct) &&
        (triage_cites(w, str(page, "\tgame dependency metadata_id\tItem:", b.metadata), b, b.metadata_line, PlanEvidenceKind.Direct) ||
         triage_cites(w, str(page, "\tgame dependency base_item_id\tItem:", b.metadata), b, b.metadata_line, PlanEvidenceKind.Direct));
}
fn triage_binding_mask(text: u8[:], audit: VariantAudit&, targets: dictionary<const u8[:], i32>&, mask: u8[>..]&) {
    var rest: const u8[:] = text;
    while rest.len > 0 {
        let row, tail, more = split_once(rest, '\n'); rest = tail;
        let src, role, dst, ok = plan_triple(row); let hit = targets.get(src); if !hit { continue; }
        let b = audit.bindings[hit]; var bit: u8 = 0; var matches = false;
        if role == "draft base item" { bit = 1; matches = dst == str("Item:", b.metadata); }
        else if role == "draft skill" { bit = 2; matches = dst == str("Skill:", b.skill); }
        else if role == "draft class_id" { bit = 4; matches = dst == str("=", b.game_class); }
        else if role == "draft skill_id" { bit = 16; matches = dst == str("=", b.skill); }
        else if role == "draft gem_effect_id" { bit = 8; matches = dst == str("=", b.new_key[b.metadata.len + 1..]); }
        if bit != 0 { mask[hit] |= if matches { bit } else { 32 }; }
    }
}
fn triage_binding_targets(audit: VariantAudit&, w: PlanWiki&, old: u8[:], now: u8[:], arena: u8[>..]&, targets: dictionary<const u8[:], i32>&) -> i64 {
    var candidates = dictionary<const u8[:], i32> {}; var withheld = 0;
    var positions: i64[>..] = []; positions.resize(audit.bindings.len, -1);
    for b, i in audit.bindings {
        if variant_effective_status(audit, b) != "review_unique_same_variant" { continue; }
        if b.old_key != b.new_key || b.new_key.len <= b.metadata.len + 1 || !starts_with(b.new_key, str(b.metadata, "#")) || !triage_binding_page(w, b) { withheld++; continue; }
        let at = arena.len; format(arena, "Gem:", b.new_key); let key = arena[at..];
        if !candidates.insert(key, i as i32) { return -1; } positions[i] = at;
    }
    var a: u8[>..] = []; a.resize(audit.bindings.len, 0); var b: u8[>..] = []; b.resize(audit.bindings.len, 0);
    triage_binding_mask(old, audit, candidates, a); triage_binding_mask(now, audit, candidates, b);
    // A competing explicit claim in the supplied index can be outside the
    // raw-source subset audited by the binder. It must still hold this path.
    for f in w.facts {
        let src, role, dst, ok = plan_triple(f.row); if role != "game identity" || !starts_with(src, "Page:") { continue; }
        let hit = candidates.get(dst); if hit { a[hit] |= 32; }
    }
    for at, i in positions { if at < 0 { continue; } if a[i] == 31 && b[i] == 31 { targets.insert(arena[at..at + 4 + audit.bindings[i].new_key.len], i as i32); } else { withheld++; } }
    return withheld;
}

fn plan_triage(capture: TriageCapture, old_facts: u8[:], new_facts: u8[:], wiki_facts: u8[:], evidence: u8[:],
               limit: i64, byte_limit: i64, out: u8[>..]&, audit: VariantAudit? = null) -> bool {
    if limit < 1 || limit > 1000 || byte_limit < 1024 || byte_limit > context_max_bytes ||
       !triage_build_label(capture.old_build) || !triage_build_label(capture.new_build) ||
       old_facts.len + wiki_facts.len > max_fact_bytes || new_facts.len + wiki_facts.len > max_fact_bytes ||
       (capture.generation_sha256.len > 0 && !source::valid_sha256(capture.generation_sha256)) { return false; }
    let texts: const u8[:][4] = [old_facts, new_facts, wiki_facts, evidence];
    for text, i in texts {
        let pin = if i == 0 { capture.old_sha256 } else if i == 1 { capture.new_sha256 } else if i == 2 { capture.wiki_sha256 } else { capture.evidence_sha256 };
        if !source::valid_sha256(pin) || !triage_input(text) || source::sha256_hex(text) != pin { return false; }
    }
    if !plan_game(old_facts) || !plan_game(new_facts) { return false; }
    var wiki = PlanWiki {}; if !plan_load_wiki(wiki, wiki_facts, evidence) { return false; }
    var binding_arena = str(""); var bound_targets = dictionary<const u8[:], i32> {}; var binding_withheld = 0;
    if audit {
        if audit.failed || !audit.old.ready || !audit.now.ready || audit.old.build != capture.old_build || audit.now.build != capture.new_build { return false; }
        binding_withheld = triage_binding_targets(audit, wiki, old_facts, new_facts, binding_arena, bound_targets);
        if binding_withheld < 0 { return false; }
    }
    var old_graph = profiling::Graph {}; var new_graph = profiling::Graph {};
    var old = profiling::Snapshot { old_graph }; var now = profiling::Snapshot { new_graph };
    if !old.load_facts(old_facts, wiki_facts) || !now.load_facts(new_facts, wiki_facts) { return false; }
    var removed: PlanSeed[>..] = []; var added: PlanSeed[>..] = [];
    let before = plan_collect_changes(old, now, removed); let after = plan_collect_changes(now, old, added);
    var groups: TriageGroup[>..] = []; triage_groups(old, now, removed, added, groups);
    var group_ids = dictionary<const u8[:], i32> {};
    for &g, i in groups { group_ids.insert(g.key, i as i32); }

    var reviews: TriageReview[>..] = []; var review_ids = dictionary<const u8[:], i32> {};
    var aa:      PlanWitness[>..]  = []; var bb: PlanWitness[>..] = [];
    fn record(entity: u8[:], witness: PlanWitness, side: i64, binding: i32 = -1) {
        let index = review_ids.get_or_insert(entity, reviews.len as i32);
        if index == reviews.len { reviews.push(TriageReview { entity }); }
        let r = &reviews[index];
        if side == 0 && r.old < 0 { r.old = aa.len as i32; r.old_binding = binding; aa.push(witness); }
        if side == 1 && r.new < 0 { r.new = bb.len as i32; r.new_binding = binding; bb.push(witness); }
    }
    var bound_depth_withheld = 0;
    fn visit(s: profiling::Snapshot&, c: PlanWitness, side: i64) {
        let entity = s.names[c.id];
        if plan_wiki_entity(entity) { record(entity, c, side); return; }
        let bind = bound_targets.get(entity);
        if !audit || !bind { return; }
        if c.hops >= plan_max_hops { bound_depth_withheld++; return; }
        let page = s.nodes.get(str("Page:", audit.bindings[bind].page)); if !page { return; }
        var held = c; held.hops++; held.kind = PlanEvidenceKind.Unresolved;
        held.reason = "variant_binding_review"; held.relationship = "candidate_variant_binding";
        record(s.names[page], held, side, bind);
    }
    let a = plan_visit_candidates(old, now, wiki, removed, old.names.len, false, bound_targets) { c => visit(old, c, 0); };
    let b = plan_visit_candidates(now, old, wiki, added, now.names.len, false, bound_targets) { c => visit(now, c, 1); };
    for seed in removed {
        record(old.names[seed.node], PlanWitness { id: seed.node, root: seed.node, trigger: seed, hops: 0, kind: PlanEvidenceKind.Candidate,
             reason: "changed_game_entity", relationship: "changed_game_entity" }, 0);
    }
    for seed in added {
        record(now.names[seed.node], PlanWitness { id: seed.node, root: seed.node, trigger: seed, hops: 0, kind: PlanEvidenceKind.Candidate,
             reason: "changed_game_entity", relationship: "changed_game_entity" }, 1);
    }
    sort(reviews) { a, b =>
        let ga = triage_grade(a, aa, bb); let gb = triage_grade(b, aa, bb);
        let da = triage_hops(a, aa, bb); let db = triage_hops(b, aa, bb);
        if ga != gb { ga < gb } else if da != db { da < db } else { compare(a.entity, b.entity) < 0 }
    };
    var prefix = str("{\"format\":\"maintainer.patch_triage.v1\",\"policy\":\"review_only\",\"publish_authorized\":false,\"source_verification\":\"not_reproduced\"");
    context_field(prefix, "old_build", capture.old_build); context_field(prefix, "new_build", capture.new_build);
    context_field(prefix, "old_sha256", capture.old_sha256); context_field(prefix, "new_sha256", capture.new_sha256);
    context_field(prefix, "wiki_sha256", capture.wiki_sha256); context_field(prefix, "evidence_sha256", capture.evidence_sha256);
    if capture.generation_sha256.len > 0 { context_field(prefix, "generation_sha256", capture.generation_sha256); }
    if audit { format(prefix, ",\"variant_candidates\":", bound_targets.count, ",\"variant_withheld_index_mismatch\":", binding_withheld, ",\"variant_paths_withheld_depth\":", bound_depth_withheld); }
    format(prefix, ",\"record_limit\":", limit, ",\"byte_limit\":", byte_limit, ",\"changed_groups\":[");
    let middle = "],\"reviews\":[";
    var footer = str(""); let reserve = TriageCounts { groups.len, reviews.len, groups.len, groups.len, groups.len, reviews.len, reviews.len };
    triage_footer(footer, groups.len, reviews.len, before, after, a, b, reserve);
    let fixed = prefix.len + middle.len + footer.len;
    if fixed > byte_limit { return false; }
    var group_json = str(""); var review_json = str(""); var included: bool[>..] = []; included.resize(groups.len, false);
    var counts = TriageCounts {};
    fn write_group(id: i32, row: u8[>..]&, summary: bool) -> bool {
        return triage_write_group(row, groups[id], id + 1, old, now, removed, added, summary, byte_limit);
    }
    fn commit_group(id: i32, row: u8[:], summary: bool) {
        if group_json.len > 0 { group_json.push(','); }
        group_json.append(row); included[id] = true; counts.groups++; if summary { counts.summaries++; }
    }
    for r in reviews {
        var ids: i32[..2] = []; var x: i32 = -1; var y: i32 = -1;
        if r.old >= 0 {
            let found = group_ids.get(triage_key(old.records[aa[r.old].trigger.fact])); guard found else { return false; } x = found;
            if !included[x] { ids.push(x); }
        }
        if r.new >= 0 {
            let found = group_ids.get(triage_key(now.records[bb[r.new].trigger.fact])); guard found else { return false; } y = found;
            if !included[y] && y != x { ids.push(y); }
        }
        if counts.groups + counts.reviews + ids.len + 1 > limit { counts.review_rows++; continue; }
        var row = str("{\"entity\":"); json::format_string(row, r.entity);
        let grade = triage_grade(r, aa, bb);
        context_field(row, "classification", ["direct_review", "held_review", "candidate_review", "changed_game_entity_review"][grade]);
        row.append(",\"investigation_request\":");
        if entity_id(r.entity) && r.entity.len <= 2048 {
            row.append("{\"query\":"); json::format_string(row, str(r.entity, " | ", if starts_with(r.entity, "Cargo") { "cargo" } else { "game" }));
            row.append(",\"limit\":20}");
        } else { row.append("null"); }
        row.append(",\"sides\":[");
        if x >= 0 { triage_side(row, old, wiki, aa[r.old], x + 1, "removed", audit, r.old_binding); }
        if y >= 0 {
            if x >= 0 { row.push(','); }
            triage_side(row, now, wiki, bb[r.new], y + 1, "added", audit, r.new_binding);
        }
        row.append("]}");
        var one = str(""); var two = str(""); var one_summary = false; var two_summary = false;
        if ids.len > 0 && !write_group(ids[0], one, false) { one.clear(); one_summary = true; if !write_group(ids[0], one, true) { return false; } }
        if ids.len > 1 && !write_group(ids[1], two, false) { two.clear(); two_summary = true; if !write_group(ids[1], two, true) { return false; } }
        fn fits() -> bool { return fixed + group_json.len + review_json.len + row.len + one.len + two.len + ids.len + 1 <= byte_limit; }
        if !fits() {
            if ids.len > 0 && !one_summary { one.clear(); one_summary = true; if !write_group(ids[0], one, true) { return false; } }
            if ids.len > 1 && !two_summary { two.clear(); two_summary = true; if !write_group(ids[1], two, true) { return false; } }
        }
        if !fits() { counts.review_bytes++; continue; }
        if ids.len > 0 { commit_group(ids[0], one, one_summary); }
        if ids.len > 1 { commit_group(ids[1], two, two_summary); }
        if review_json.len > 0 { review_json.push(','); }
        review_json.append(row); counts.reviews++;
    }
    for g, i in groups {
        if included[i] { continue; }
        if counts.groups + counts.reviews >= limit { counts.group_rows++; continue; }
        var row = str(""); var summary = false;
        fn fits() -> bool { return fixed + group_json.len + review_json.len + row.len + 1 <= byte_limit; }
        if !write_group(i as i32, row, false) || !fits() {
            row.clear(); summary = true;
            if !write_group(i as i32, row, true) || !fits() { counts.group_bytes++; continue; }
        }
        commit_group(i as i32, row, summary);
    }
    var final_footer = str(""); triage_footer(final_footer, groups.len, reviews.len, before, after, a, b, counts);
    if prefix.len + group_json.len + middle.len + review_json.len + final_footer.len > byte_limit { return false; }
    out.append(prefix); out.append(group_json); out.append(middle); out.append(review_json); out.append(final_footer); return true;
}
