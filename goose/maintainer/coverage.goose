namespace maintainer;
import std;
import json;
import dictionary;
import source;

const coverage_game_families: const u8[:][8] = ["Item", "Gem", "Skill", "Modifier", "Passive", "Area", "Monster", "Ascendancy"];
struct CoverageFamily { ids: i64 = 0, available: i64 = 0, unavailable: i64 = 0, unknown: i64 = 0, conflicted: i64 = 0,
    supplied_exact: i64 = 0, exact: i64 = 0, duplicate: i64 = 0, dependency: i64 = 0, gaps: i64 = 0 }
struct CoverageEntity {
    family: i32, at: i32, len: i32, availability: u8 = 0, // true=1, false=2, contradictory=3
    claims: i32                                      = 0, reproduced: i32 = 0, dependency: bool = false,
    fact:   i32                                      = -1,
}
struct CoverageReview { subject: const u8[:], reason: const u8[:], priority: i32, fact: i32 = -1 }
fn coverage_family(entity: u8[:]) -> i64 {
    let kind, key, colon = split_once(entity, ':');
    for name, i in coverage_game_families { if name == kind { return i; } }
    return -1;
}
fn coverage_strength(c: Corpus&, w: PlanWiki&, fact: i32, origin: u8[:] = "", replay: CoverageVerification? = null) -> i32 {
    if plan_edge_kind(w, fact, origin) == PlanEvidenceKind.Unresolved { return 0; }
    var cursor = w.facts[fact].evidence; var count = 0; var direct = true;
    while cursor >= 0 {
        let e = w.evidence[cursor]; let found = c.titles.get(e.page);
        if !found { return 0; }
        let p = c.pages[found];
        if e.revision != p.revision || e.line > p.lines || (origin.len > 0 && origin != e.page) { return 0; }
        if replay && replay.pages[found].status != ReplayStatus.Reproduced { return 0; }
        direct = direct && e.kind == PlanEvidenceKind.Direct;
        count++; cursor = e.next;
    }
    if count == 0 || count != w.facts[fact].count { return 0; }
    return if direct && plan_edge_kind(w, fact, origin) == PlanEvidenceKind.Direct { 2 } else { 1 };
}
fn coverage_identity_ns(kind: i32, ns: i32) -> bool {
    return match kind { 0, 1, 7 => ns == 0, 3 => ns == 10004, 4 => ns == 10002,
        5 => ns == 10012, 6 => ns == 0 || ns == 10006, _ => false };
}
fn coverage_review_less(a: CoverageReview, b: CoverageReview) -> bool {
    if a.priority != b.priority { return a.priority < b.priority; }
    let order = compare(a.subject, b.subject);
    if order != 0 { return order < 0; }
    let r = compare(a.reason, b.reason);
    return if r != 0 { r < 0 } else { a.fact < b.fact };
}
fn coverage_add(reviews: CoverageReview[>..]&, item: CoverageReview, total: i64&, limit: i64) {
    total++;
    // Bounded max heap: keep only best review prefix, no all-candidate rows.
    if limit <= 0 { return; }
    if reviews.len < limit {
        reviews.push(item); var i = reviews.len - 1;
        while i > 0 {
            let parent = (i - 1) / 2;
            if !coverage_review_less(reviews[parent], reviews[i]) { break; }
            let old = reviews[parent]; reviews[parent] = reviews[i]; reviews[i] = old; i = parent;
        }
    } else if coverage_review_less(item, reviews[0]) {
        reviews[0] = item; var i = 0;
        while 2 * i + 1 < reviews.len {
            var j = 2 * i + 1;
            if j + 1 < reviews.len && coverage_review_less(reviews[j], reviews[j + 1]) { j++; }
            if !coverage_review_less(reviews[i], reviews[j]) { break; }
            let old = reviews[i]; reviews[i] = reviews[j]; reviews[j] = old; i = j;
        }
    }
}
fn coverage_evidence(out: u8[>..]&, w: PlanWiki&, fact: i32) {
    if fact < 0 { return; }
    out.append(",\"fact\":{"); plan_write_triple(out, w.facts[fact].row); out.append("},\"wiki_evidence\":[");
    var cursor = w.facts[fact].evidence; var count = 0;
    while cursor >= 0 && count < 8 {
        if count > 0 { out.push(','); }
        let e = w.evidence[cursor]; count++;
        out.append("{\"page\":"); json::format_string(out, e.page);
        format(out, ",\"revision\":", e.revision, ",\"line\":", e.line, ",\"confidence\":");
        json::format_string(out, plan_kind(e.kind)); out.push('}'); cursor = e.next;
    }
    var omitted = 0;
    while cursor >= 0 { omitted++; cursor = w.evidence[cursor].next; }
    format(out, "],\"evidence_withheld\":", omitted);
}
fn coverage_audit(c: Corpus&, game_facts: u8[:], wiki_facts: u8[:], evidence: u8[:], limit: i64,
    out: u8[>..]&, capture: ParseCapture? = null, parse_raw: u8[:] = "", replay: CoverageVerification? = null) -> bool {
    if limit < 0 || limit > 10000 || game_facts.len > 128 * 1024 * 1024 || !plan_game(game_facts) ||
        !coverage_inputs(wiki_facts, evidence) || (capture && parse_raw.len == 0) || (!capture && parse_raw.len > 0) { return false; }
    var w = PlanWiki {};
    if !plan_load_wiki(w, wiki_facts, evidence) { return false; }
    if replay && (!replay.ready || replay.pages.len != c.pages.len ||
        replay.wiki_sha != source::sha256_bytes(wiki_facts) || replay.evidence_sha != source::sha256_bytes(evidence)) { return false; }
    var entities = dictionary<const u8[:], CoverageEntity> {};
    var families: CoverageFamily[8] = [CoverageFamily {}; 8];
    var tail:     const u8[:]       = game_facts;
    var game_rows = 0;
    while tail.len > 0 {
        let at = game_facts.len - tail.len;
        let row, rest, more = split_once(tail, '\n'); tail = rest; game_rows++;
        let entity, role, target, valid = plan_triple(row);
        if row.len > 65536 || game_rows > 2000000 || entity.len > 4096 || (target[0] != '=' && target.len > 4096) { return false; }
        let family = coverage_family(entity);
        if family < 0 { continue; }
        let item: CoverageEntity& = entities.get_or_insert(entity, CoverageEntity { family: family as i32, at: at as i32, len: entity.len as i32 });
        if role == "is_in_game" {
            if target == "=true" || target == "=1" { item.availability |= 1; }
            else if target == "=false" || target == "=0" { item.availability |= 2; }
        }
    }
    var reviews: CoverageReview[>..] = []; var total: i64 = 0;
    var held = 0; var unbound = 0; var unresolved = 0; var references = 0; var exact_refs = 0;
    var declarations = dictionary<const u8[:], bool> {};
    for fact, i in w.facts {
        let src, role, dst, valid = plan_triple(fact.row);
        if plan_symbol_declaration(src, role, dst) && coverage_strength(c, w, i as i32, dst[5..], replay) == 2 { declarations.get_or_insert(src, true); }
        if ends_with(role, " unresolved") || ends_with(role, "_unresolved") {
            unresolved++;
            if role == "game identity unresolved" { held++; }
            coverage_add(reviews, CoverageReview { src, "unresolved_lexical_source", 1, i as i32 }, total, limit);
        }
        if !starts_with(src, "Page:") || !plan_explicit_mapping(role) { continue; }
        let entity = entities.get(dst); if !entity { continue; }
        if role != "game identity" { entity.dependency = true; continue; }
        let owner = c.titles.get(src[5..]);
        let supplied = owner && coverage_identity_ns(entity.family, c.pages[owner].ns) &&
            coverage_strength(c, w, i as i32, src[5..]) == 2 && !plan_page_hold(w, src);
        if !supplied {
            unbound++;
            coverage_add(reviews, CoverageReview { src, "identity_not_exactly_revision_bound_or_held", 1, i as i32 }, total, limit);
            continue;
        }
        guard owner else { continue; }
        entity.claims++;
        if entity.fact < 0 { entity.fact = i as i32; }
        if !replay || replay.pages[owner].status == ReplayStatus.Reproduced { entity.reproduced++; }
        else { coverage_add(reviews, CoverageReview { src, "identity_not_source_reproduced", 1, i as i32 }, total, limit); }
    }
    // A symbol absence is not a wiki-wide deletion. If the owner partition
    // is not reproduced, the review explicitly concerns only supplied facts.
    for fact, i in w.facts {
        let src, role, dst, valid = plan_triple(fact.row);
        if !starts_with(src, "Page:") || !plan_symbol_reference(role, dst) { continue; }
        references++;
        if declarations.contains(dst) { exact_refs++; continue; }
        let k, key, colon = split_once(dst, ':');
        let owner, symbol, hash = split_once(key, '#');
        let p = c.titles.get(owner);
        if p && coverage_strength(c, w, i as i32, src[5..], replay) > 0 {
            coverage_add(reviews, CoverageReview { dst, "declaration_not_observed_in_supplied_owner_index_only", 3, i as i32 }, total, limit);
        }
    }
    entities.each() { key, item =>
        let name = game_facts[item.at..item.at + item.len];
        let f = &families[item.family]; f.ids++;
        if item.availability == 1 { f.available++; } else if item.availability == 2 { f.unavailable++; }
        else if item.availability == 3 { f.conflicted++; } else { f.unknown++; }
        if item.claims == 1 { f.supplied_exact++; }
        if item.reproduced == 1 && item.claims == 1 { f.exact++; }
        if item.claims > 1 {
            f.duplicate++;
            coverage_add(reviews, CoverageReview { name, "multiple_exact_identity_claims", 0, item.fact }, total, limit);
        }
        if item.dependency { f.dependency++; }
        if item.reproduced == 0 && item.availability != 2 && item.family != 2 {
            f.gaps++;
            coverage_add(reviews, CoverageReview { name, "no_exact_identity_in_supplied_scope", if item.availability == 1 { 2 } else { 4 }, item.fact }, total, limit);
        }
    };
    var reproduced = 0; var mismatched = 0; var unsupported = 0; var failed = 0; var pending = 0;
    if replay {
        for p, i in replay.pages {
            match p.status {
                Reproduced => { reproduced++; },
                Mismatch => { mismatched++; coverage_add(reviews, CoverageReview { c.corpus_title(c.pages[i]), "source_partition_mismatch", 0 }, total, limit); },
                Unsupported => { unsupported++; },
                ExtractionFailed => { failed++; },
                Pending => { pending++; },
            };
        }
    }
    sort(reviews, coverage_review_less);
    var stage = str("{\"schema\":\"maintainer.coverage.v1\",\"policy\":\"review_only\",\"scope\":\"supplied_corpus_and_lexical_facts_only_not_live_or_rendered_coverage\",\"evidence_binding\":");
    json::format_string(stage, if replay { "source_partition_replay" } else { "supplied_revision_and_line_claims_not_source_reproduced" });
    format(stage, ",\"pages\":", c.pages.len, ",\"game_fact_rows\":", game_rows, ",\"wiki_fact_records\":", w.facts.len, ",\"evidence_rows\":", w.evidence.len,
        ",\"held_identity_facts\":", held, ",\"unbound_identity_claims\":", unbound, ",\"unresolved_facts\":", unresolved,
        ",\"symbol_references\":", references, ",\"declarations_observed\":", exact_refs, ",\"complete_namespaces\":[");
    var first = true;
    if !replay || !replay.active_generation {
        for scope in c.coverage { if corpus_complete(scope) { if !first { stage.push(','); } first = false; format(stage, scope.ns); } }
    }
    stage.append("],\"families\":{");
    for f, i in families {
        if i > 0 { stage.push(','); }
        json::format_key(stage, coverage_game_families[i]);
        format(stage, "{\"explicit_source_ids\":", f.ids, ",\"available\":", f.available, ",\"unavailable\":", f.unavailable,
            ",\"availability_unknown\":", f.unknown, ",\"availability_conflict\":", f.conflicted,
            ",\"supplied_exact_identity_ids\":", f.supplied_exact, ",\"exact_identity_ids\":", f.exact,
            ",\"source_reproduced_identity_ids\":", if replay { f.exact } else { 0 },
            ",\"duplicate_identity_ids\":", f.duplicate, ",\"dependency_ids\":", f.dependency, ",\"gap_review_ids\":", f.gaps, "}");
    }
    stage.push('}');
    if replay {
        var checked = 0; for value in replay.checked { if value { checked++; } }
        format(stage, ",\"source_verification\":{\"reproduced_pages\":", reproduced, ",\"mismatched_pages\":", mismatched,
            ",\"unsupported_pages\":", unsupported, ",\"extraction_failed_pages\":", failed, ",\"unchecked_pages\":", pending,
            ",\"checked_sources\":", checked, ",\"total_sources\":", replay.checked.len,
            ",\"outside_source_evidence_rows\":", replay.outside_source_evidence_rows,
            ",\"supplied_partition_complete\":", if reproduced == c.pages.len && replay.outside_source_evidence_rows == 0 && checked == replay.checked.len { "true" } else { "false" });
        if replay.active_generation {
            stage.append(",\"source_scope\":\"sealed_active_generation_selected_rows_only\",\"generation_sha256\":");
            corpus_json_digest(stage, replay.binding);
            format(stage, ",\"active_pages\":", c.pages.len, ",\"checked_active_pages\":", c.pages.len - pending, ",\"inactive_retained_source_rows\":", replay.inactive_rows);
        }
        stage.push('}');
    }
    format(stage, ",\"review_counts\":{\"total\":", total, ",\"emitted\":", reviews.len, ",\"withheld\":", total - reviews.len, "},\"reviews\":[");
    for r, i in reviews {
        if i > 0 { stage.push(','); }
        stage.append("{\"subject\":"); json::format_string(stage, r.subject);
        stage.append(",\"reason\":"); json::format_string(stage, r.reason);
        format(stage, ",\"priority\":", r.priority, ",\"disposition\":\"review_only\"");
        coverage_evidence(stage, w, r.fact); stage.push('}');
        if stage.len > 16 * 1024 * 1024 { return false; }
    }
    stage.push(']');
    if capture {
        let page = c.ids.get(capture.pageid);
        let bound = page && c.pages[page].revision == capture.revid && c.pages[page].ns == capture.ns && c.corpus_title(c.pages[page]) == capture.title;
        let comparable = bound && (!replay || (page && replay.pages[page].status == ReplayStatus.Reproduced));
        var obs = str(""); var cov = str(""); var cmp = str("");
        if !compare_observed(parse_raw, capture, if comparable { wiki_facts } else { "" }, if comparable { evidence } else { "" }, obs, cov, cmp, source::sha256_hex) { return false; }
        stage.append(",\"parse_observation\":{\"source_revision_bound\":"); stage.append(if bound { "true" } else { "false" });
        stage.append(",\"static_comparison_binding\":"); json::format_string(stage, if !comparable { "unavailable" } else if replay { "source_reproduced" } else { "supplied_claims_only" });
        stage.append(",\"comparison_tsv\":"); json::format_string(stage, cmp); stage.push('}');
    }
    stage.append("}\n");
    if stage.len > 16 * 1024 * 1024 { return false; }
    out.append(stage); return true;
}
fn audit_coverage(c: Corpus&, game: u8[:], wiki: u8[:], evidence: u8[:], limit: i64, out: u8[>..]&,
    capture: ParseCapture? = null, parse_raw: u8[:] = "") -> bool {
    return coverage_audit(c, game, wiki, evidence, limit, out, capture, parse_raw);
}
fn audit_verified_coverage(c: Corpus&, v: CoverageVerification&, game: u8[:], wiki: u8[:], evidence: u8[:], limit: i64, out: u8[>..]&,
    capture: ParseCapture? = null, parse_raw: u8[:] = "") -> bool {
    return !v.active_generation && coverage_binding_ok(v, coverage_corpus_binding(c), wiki, evidence) &&
        coverage_audit(c, game, wiki, evidence, limit, out, capture, parse_raw, v);
}
