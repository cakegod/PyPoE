namespace maintainer;
import source from "../source";
import profiling from "../profiling";
import std;
import json;
import dictionary;

// Review-only unique metadata+skill+class binding across two pinned drafts.
// No display-name matching or promotion to the ordinary identity graph.
struct VariantEntry { key: const u8[:], count: i64, eligible: bool }
root struct VariantIndex {
    arena: u8[>..]     = [], by_identity: dictionary<const u8[:], VariantEntry> = dictionary<const u8[:], VariantEntry> {},
    build: const u8[:] = "", sha256: const u8[:] = "", ready: bool = false,
}
struct VariantBinding {
    page:           const u8[:], pageid: i64, revision: i64, metadata: const u8[:], skill: const u8[:], game_class: const u8[:],
    old_key:        const u8[:], new_key: const u8[:], explicit_variant: const u8[:], status: const u8[:], old_count: i64, new_count: i64,
    content_sha256: const u8[:], metadata_line: i64, skill_line: i64, class_line: i64, variant_line: i64,
}
root struct VariantAudit {
    old:          VariantIndex&, now: VariantIndex&, arena: u8[>..] = [], bindings: VariantBinding[>..] = [],
    claims:       dictionary<const u8[:], i64>                      = dictionary<const u8[:], i64> {},
    claimed_keys: dictionary<const u8[:], bool>                     = dictionary<const u8[:], bool> {},
    titles:       dictionary<const u8[:], bool>                     = dictionary<const u8[:], bool> {},
    ids:          dictionary<i64, bool>                             = dictionary<i64, bool> {}, revisions: dictionary<i64, bool> = dictionary<i64, bool> {},
    failed:       bool                                              = false,
}
fn variant_group(metadata: u8[:], skill: u8[:], cls: u8[:]) -> u8[>..] { return str(metadata, "\t", skill, "\t", cls); }
fn variant_index<Hash>(index: VariantIndex&, raw: u8[:], capture: DraftCapture) -> bool {
    if index.ready || index.arena.len > 0 || capture.topic != "gem" || capture.records <= 0 || capture.records > 1000000 || raw.len == 0 || raw.len > draft_projection_limit ||
       !source::valid_patch(capture.build) || !source::valid_sha256(capture.sha256) || !source::valid_utf8(raw) || Hash(raw) != capture.sha256 { return false; }
    var keys = str(""); var seen = dictionary<const u8[:], bool> {}; var count = 0;
    let valid = profiling::visit_drafts(raw, "gem") { id, page, fields =>
        let cls = draft_field(fields, "class_id"); let skill = draft_field(fields, "skill_id"); let effect = draft_field(fields, "gem_effect_id");
        if id.len > 4096 || skill.len > 256 || effect.len > 256 || index.arena.len > draft_projection_limit - 16384 || !game_metadata(id) || !game_id_token(skill) || !game_id_token(effect) || !contains(["Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"], cls) { return false from variant_index; }
        let key = str(id, "#", effect); let at = keys.len; keys.append(key); if !seen.insert(keys[at..], true) { return false from variant_index; }
        let group = variant_group(id, skill, cls); let hit = index.by_identity.get(group);
        let eligible = !game_legacy_metadata(id) && !game_internal_effect(skill, draft_field(fields, "gem_description")) && draft_field(fields, "removal_version").len == 0;
        if hit { hit.count++; hit.eligible = false; } else {
            let start = index.arena.len; index.arena.append(group); let g = index.arena[start..]; let k = index.arena.len; index.arena.append(key);
            index.by_identity.insert(g, VariantEntry { index.arena[k..], 1, eligible });
        }
        count++; count <= capture.records
    };
    if !valid || count != capture.records { return false; }
    let at = index.arena.len; index.arena.append(capture.build); index.build = index.arena[at..]; let sha = index.arena.len; index.arena.append(capture.sha256); index.sha256 = index.arena[sha..];
    index.ready = true; return true;
}
fn variant_effective_status(audit: VariantAudit&, b: VariantBinding) -> const u8[:] {
    if b.status != "review_unique_same_variant" { return b.status; }
    let hit = audit.claims.get(variant_group(b.metadata, b.skill, b.game_class));
    return if hit && hit == 1 && !audit.claimed_keys.contains(b.new_key) { "review_unique_same_variant" } else { "held_competing_supplied_wiki_articles" };
}
fn variant_page(audit: VariantAudit&, title: u8[:], ns: i64, pageid: i64, latest: i64, revision: i64, model: u8[:], content: u8[:]) -> bool {
    if audit.failed || !audit.old.ready || !audit.now.ready || audit.old.build == audit.now.build || !corpus_identity(title, ns, pageid, revision) || !corpus_model_valid(model) ||
       latest < 0 || (latest > 0 && latest < revision) || content.len > corpus_max_page || !source::valid_utf8(content) || audit.ids.count >= corpus_max_pages ||
       audit.arena.len > draft_projection_limit - title.len - 8192 || audit.ids.contains(pageid) || audit.revisions.contains(revision) || audit.titles.contains(title) { audit.failed = true; return false; }
    let start = audit.arena.len; audit.arena.append(title); let stored_title = audit.arena[start..];
    audit.titles.insert(stored_title, true); audit.ids.insert(pageid, true); audit.revisions.insert(revision, true);
    if ns != 0 || model != "wikitext" { return true; }
    // The existing conservative game mapper establishes exact literal
    // dependency fields and flags historical/hidden/unreleased articles.
    var facts = profiling::Facts {}; var evidence = str("");
    if !scan_game_page(facts, evidence, title, revision, content) { audit.failed = true; return false; }
    var selected = default<WikiSpan>(); var boxes = 0;
    let balanced = each_construct(content, true) { span =>
        if span.kind == WikiKind.Template && game_box(content[span.head_start..span.head_end]) == GameBox.Item {
            boxes++; if span.top && !span.dynamic && !span.ambiguous { selected = span; }
        }
    };
    if !balanced || boxes != 1 || selected.end <= selected.start { return true; }
    var fields = dictionary<const u8[:], GameParam> {}; var clean = true;
    let parsed = each_argument(content, selected) { arg =>
        let key = trim(content[arg.key_start..arg.key_end]); let value = trim(content[arg.value_start..arg.value_end]);
        if !arg.named || !fields.insert(key, GameParam { key, value, arg.line }) { clean = false; }
    };
    if !parsed || !clean { return true; }
    let cls = fields.get("class_id"); let skill = fields.get("skill_id"); let primary = fields.get("metadata_id"); let alias = fields.get("base_item_id"); let effect = fields.get("gem_effect_id");
    if !cls || !skill || (!primary && !alias) || (primary && alias) || !contains(["Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"], cls.value) || !game_id_token(skill.value) { return true; }
    let id = if primary { primary } else if alias { alias } else { return true; }; let meta = id.value; if meta.len > 4096 || skill.value.len > 256 || !game_metadata(meta) { return true; }
    if effect && effect.value.len <= 256 && game_id_token(effect.value) { let k = str(meta, "#", effect.value); if !audit.claimed_keys.contains(k) { let at = audit.arena.len; audit.arena.append(k); audit.claimed_keys.insert(audit.arena[at..], true); } }
    let group = variant_group(meta, skill.value, cls.value); let a = audit.old.by_identity.get(group); let b = audit.now.by_identity.get(group);
    var meta_direct = false; var skill_direct = false; var held = false;
    for row in split(evidence, '\n') {
        if row.len == 0 { continue; } let v = split(row, '\t'); if v.len != 7 { audit.failed = true; return false; }
        if (v[1] == "game dependency metadata_id" || v[1] == "game dependency base_item_id") && v[2] == str("Item:", meta) && v[6] == "direct" { meta_direct = true; }
        if v[1] == "game dependency skill_id" && v[2] == str("Skill:", skill.value) && v[6] == "direct" { skill_direct = true; }
        if v[1] == "game identity unresolved" && v[2] != "=missing or invalid explicit gem_effect_id" { held = true; }
    }
    let old_count = if a { a.count } else { 0 }; let new_count = if b { b.count } else { 0 }; let old_key = if a && a.count == 1 { a.key } else { "" }; let new_key = if b && b.count == 1 { b.key } else { "" };
    let status = if held || !meta_direct || !skill_direct { "held_unproven_wiki_identity" }
        else if latest != revision { "held_revision_not_confirmed_latest" }
        else if effect { if effect.value.len <= 256 && game_id_token(effect.value) { "held_explicit_variant_already_supplied" } else { "held_nonliteral_explicit_variant" } }
        else if old_count != 1 || new_count != 1 { "held_missing_or_ambiguous_draft_identity" }
        else if !a || !b || !a.eligible || !b.eligible { "held_unsupported_draft_identity" }
        else if old_key != new_key { "held_variant_changed" } else { "review_unique_same_variant" };
    // All exact tuple claims compete, including held/stale/explicit pages;
    // no completeness claim about unprovided wiki pages follows.
    let hit = audit.claims.get(group); if hit { hit++; } else { let at = audit.arena.len; audit.arena.append(group); audit.claims.insert(audit.arena[at..], 1); }
    fn save(v: u8[:]) -> const u8[:] { let at = audit.arena.len; audit.arena.append(v); return audit.arena[at..]; }
    let metadata = save(meta); let skill_id = save(skill.value); let game_class = save(cls.value); let explicit = save(if effect && effect.value.len <= 256 && game_id_token(effect.value) { effect.value } else { "" }); let hash = save(source::sha256_hex(content));
    audit.bindings.push(VariantBinding { stored_title, pageid, revision, metadata, skill_id, game_class, old_key, new_key, explicit, status, old_count, new_count, hash, id.line, skill.line, cls.line, if effect { effect.line } else { 0 } });
    return true;
}
const variant_bindings_header = "page\tpageid\trevision\tcontent_sha256\tmetadata_id\tskill_id\tclass_id\texplicit_variant\told_key\tnew_key\told_count\tnew_count\told_build\tnew_build\told_sha256\tnew_sha256\tmetadata_line\tskill_line\tclass_line\tvariant_line\tstatus\n";
fn variant_report(audit: VariantAudit&, out: u8[>..]&, candidates: profiling::Facts&) -> bool {
    if audit.failed || !audit.old.ready || !audit.now.ready || audit.old.build == audit.now.build { return false; }
    var rows = str(variant_bindings_header); var facts = profiling::Facts {};
    for b in audit.bindings {
        let status = variant_effective_status(audit, b);
        let line = str(b.page, "\t", b.pageid, "\t", b.revision, "\t", b.content_sha256, "\t", b.metadata, "\t", b.skill, "\t", b.game_class, "\t", b.explicit_variant, "\t", b.old_key, "\t", b.new_key, "\t", b.old_count, "\t", b.new_count, "\t", audit.old.build, "\t", audit.now.build, "\t", audit.old.sha256, "\t", audit.now.sha256, "\t", b.metadata_line, "\t", b.skill_line, "\t", b.class_line, "\t", b.variant_line, "\t", status, "\n");
        if rows.len > draft_projection_limit - line.len { return false; } rows.append(line);
        if status == "review_unique_same_variant" { if facts.rows.len > draft_projection_limit - b.page.len - b.new_key.len - 64 { return false; } facts.fact_link("Page", b.page, "game variant candidate", "Gem", b.new_key); }
    }
    if out.len > draft_projection_limit - rows.len || candidates.rows.len > draft_projection_limit - facts.rows.len { return false; }
    out.append(rows); candidates.rows.append(facts.rows); return true;
}
