namespace maintainer;
import source from "../source";
import profiling from "../profiling";
import std;
import json;
import dictionary;

// Caller-declared export/build pin, not an installed-client or renderer proof.
struct DraftCapture { topic: const u8[:], build: const u8[:], sha256: const u8[:], records: i64 }
const draft_projection_limit = 256 * 1024 * 1024;
const draft_fields_header = "entity\tfield\tvalue_json\ttopic\tbuild\tdraft_sha256\tordinal\tprovenance\n";
fn draft_field(f: profiling::DraftFields&, name: u8[:]) -> const u8[:] { let hit = f.values.get(name); return if hit { hit } else { "" }; }
fn draft_key(key: u8[:]) -> bool {
    if key.len == 0 || key.len > 128 { return false; }
    for v in key { if !ascii::is_alnum(v) && v != '_' && v != '-' && v != ' ' { return false; } } return true;
}
fn draft_scalar(s: u8[:]) -> bool {
    if s.len == 0 || s.len > 65536 { return false; }
    for ch in s { if ch < 32 || ch == 127 { return false; } } return true;
}
fn draft_decimal(s: u8[:], signed: bool = true) -> bool {
    if s.len == 0 || s.len > 24 { return false; } var i = 0; if s[0] == '-' && signed { i++; }
    let start = i; while i < s.len && ascii::is_digit(s[i]) { i++; } if i == start { return false; }
    if i == s.len { return true; } if s[i] != '.' { return false; } i++; let fraction = i;
    while i < s.len && ascii::is_digit(s[i]) { i++; } return i == s.len && i > fraction;
}
fn draft_validate_fields(topic: u8[:], f: profiling::DraftFields&) -> bool {
    for key in f.names {
        if !draft_key(key) { return false; } let value = draft_field(f, key); if !source::valid_utf8(value) || value.len > 1048576 || contains(value, 0) { return false; }
        if topic == "mod" && game_numbered(key, "stat", "_id") {
            if !game_id_token(value, true) { return false; } let stem = key[..key.len - 3];
            let lo = f.values.get(str(stem, "_min")); let hi = f.values.get(str(stem, "_max"));
            if !lo || !hi { return false; } let a, yes = parse_int(lo); let b, ok = parse_int(hi); if !yes || !ok || a > b { return false; }
        }
        if topic == "mod" && (game_numbered(key, "stat", "_min") || game_numbered(key, "stat", "_max")) {
            if !f.values.contains(str(key[..key.len - 4], "_id")) { return false; }
        }
        if topic == "gem" && ends_with(key, "_cost_amounts") {
            let prefix = key[..key.len - "_cost_amounts".len]; let explicit = f.values.get(str(prefix, "_cost_types"));
            let fallback = f.values.get("static_cost_types"); let types = if explicit { explicit } else if fallback { fallback } else { "" };
            if types.len > 0 {
                let amounts = split(value, ','); let kinds = split(types, ','); if amounts.len != kinds.len { return false; }
                for amount in amounts { if !draft_decimal(trim(amount)) { return false; } }
            }
        }
    }
    return true;
}
fn draft_kind(topic: u8[:]) -> const u8[:] { return if topic == "gem" { "Gem" } else if topic == "mod" { "Modifier" } else if topic == "passive" { "Passive" } else { "Item" }; }
fn draft_identity(topic: u8[:], id: u8[:], f: profiling::DraftFields&) -> u8[>..] {
    if topic == "item" || topic == "gem" {
        let cls = draft_field(f, "class_id"); let gem = contains(["Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"], cls);
        let rarity = draft_field(f, "rarity_id"); if !game_metadata(id) || !draft_scalar(cls) || (rarity.len > 0 && rarity != "normal") || game_legacy_metadata(id) { return []; }
        if gem != (topic == "gem") || (topic == "item" && f.values.contains("base_item_id")) { return []; }
        if topic == "gem" { let variant = draft_field(f, "gem_effect_id"); let skill = draft_field(f, "skill_id"); if !game_id_token(variant) || !game_id_token(skill) || game_internal_effect(skill, draft_field(f, "gem_description")) { return []; } return str(id, "#", variant); }
        return str(id);
    }
    return if game_id_token(id) { str(id) } else { str("") };
}
fn draft_project_field(key: u8[:], value: u8[:]) -> bool {
    // All values are literal exporter observations; no arbitrary prose/link
    // becomes a typed dependency. Keep the high-value scalar fields in graph.
    if !draft_scalar(value) { return false; }
    if contains(["name", "class_id", "rarity_id", "required_level", "max_level", "required_strength", "required_dexterity", "required_intelligence", "size_x", "size_y", "block", "weapon_range", "attack_speed", "critical_strike_chance", "reload_time", "movement_speed", "gem_tier", "cast_time", "skill_id", "gem_effect_id", "domain_name", "generation_type", "is_keystone", "is_notable", "is_free", "skill_points", "weapon_points_granted", "ascendancy_class", "is_in_game", "tags"], key) { return true; }
    for prefix in ["physical_damage", "armour", "evasion", "energy_shield", "ward", "accuracy", "life", "mana"] { if starts_with(key, prefix) && draft_decimal(value) { return true; } }
    for prefix in ["stat", "spawn_weight", "generation_weight", "granted_effect", "implicit", "static_", "level", "quality_type"] { if starts_with(key, prefix) { return true; } }
    return false;
}
fn project_drafts<Hash>(raw: u8[:], capture: DraftCapture, facts: profiling::Facts&, fields: u8[>..]&) -> bool {
    if !contains(["item", "gem", "mod", "passive"], capture.topic) || capture.records <= 0 || capture.records > 1000000 || raw.len == 0 || raw.len > draft_projection_limit ||
       !source::valid_patch(capture.build) || !source::valid_sha256(capture.sha256) || !source::valid_utf8(raw) || Hash(raw) != capture.sha256 { return false; }
    var stage = profiling::Facts {}; var report = str(draft_fields_header); var keys = str(""); var seen = dictionary<const u8[:], bool> {}; var ordinal = 0;
    let kind = draft_kind(capture.topic);
    let valid = profiling::visit_drafts(raw, capture.topic) { id, page, f =>
        let key = draft_identity(capture.topic, id, f); if key.len == 0 || !draft_validate_fields(capture.topic, f) { return false from project_drafts; }
        let start = keys.len; keys.append(key); if !seen.insert(keys[start..], true) { return false from project_drafts; } ordinal++;
        if ordinal > capture.records { return false from project_drafts; }
        if capture.topic == "gem" { stage.fact_link(kind, key, "draft base item", "Item", id); stage.fact_link(kind, key, "draft skill", "Skill", draft_field(f, "skill_id")); }
        for name in f.names {
            let value = draft_field(f, name);
            let entity = str(kind, ":", key);
            if report.len > draft_projection_limit - value.len * 6 - entity.len - name.len - 256 { return false from project_drafts; }
            format(report, entity, "\t", name, "\t"); json::format_string(report, value);
            format(report, "\t", capture.topic, "\t", capture.build, "\t", capture.sha256, "\t", ordinal, "\tdeclared_export\n");
            let rel = str("draft ", name);
            if stage.rows.len > draft_projection_limit - value.len - entity.len - name.len - 256 { return false from project_drafts; }
            if game_numbered(name, "implicit", "") && game_id_token(value) { stage.fact_link(kind, key, rel, "Modifier", value); }
            else if ends_with(name, "_id") && (game_numbered(name, "stat", "_id") || game_numbered(name, "static_stat", "_id") || game_numbered(name, "quality_type1_stat", "_id")) && game_id_token(value, true) { stage.fact_link(kind, key, rel, "Stat", value); }
            else if game_numbered(name, "granted_effect", "_id") && capture.topic == "mod" && game_id_token(value) { stage.fact_link(kind, key, rel, "Skill", value); }
            else if name == "granted_skill" && game_id_token(value) { stage.fact_link(kind, key, rel, "Skill", value); }
            else if draft_project_field(name, value) { stage.note(kind, key, rel, value); }
        }
        true
    };
    if !valid || ordinal != capture.records || facts.rows.len > draft_projection_limit - stage.rows.len || fields.len > draft_projection_limit - report.len { return false; }
    facts.rows.append(stage.rows); fields.append(report); return true;
}
