// Review holds belong to a single variant, even when siblings share an effect.
import std;
import game from "../game";

enum GemDetail {
    Text { value: const u8[:] },
    Number { value: i64 },
    Texts { values: const u8[:][:] },
    Numbers { values: i64[:] },
}
struct FindingDetail { key: const u8[:], value: GemDetail }
struct GemFinding { check: const u8[:], first: i64, error: bool }

root struct GemAudit {
    internal: const u8[:]        = "",
    reasons:  u8[>..]            = [],
    items:    GemFinding[>..]    = [],
    details:  FindingDetail[>..] = [],
    bytes:    u8[>..]            = [],
    strings:  const u8[:][>..]   = [],
    numbers:  i64[>..]           = [],
    failed:   bool               = false,
}

fn internal_gem(id: u8[:], description: u8[:]) -> const u8[:] {
    if id == "DoLiterallyNothingPlayer" { return "Placeholder effect"; }
    if id == "UnusablePlayer" { return "Removed skill"; }
    if id == "PlaytestAttack" || id == "PlaytestSlam" || id == "PlaytestSpell" { return "Playtest skill"; }
    if starts_with(description, "[DNT") || starts_with(description, "[UNUSED") { return "Primary description marked internal by the client"; }
    return "";
}

fn gem_placeholder(value: u8[:]) -> bool {
    for c, i in value {
        if c != '{' { continue; }
        var end = i + 1;
        while end < value.len && gem_is_digit(value[end]) { end++; }
        if end > i + 1 && end < value.len && value[end] == '}' { return true; }
    }
    return false;
}

fn finding_label(check: u8[:]) -> u8[>..] {
    if check == "fewer_sections_than_stat_owners" { return str("Fewer visible sections than stat sets"); }
    if check == "no_description" { return str("Missing description"); }
    if check == "repeated_section_lines" { return str("Repeated lines across sections"); }
    if check == "engraving_tier_outside_projection" { return str("No playable level for this engraving tier"); }
    if check == "unlocalized_tooltip" { return str("Tooltip contains untranslated text"); }
    var out: u8[>..] = [];
    format_replaced(out, check, "_", " ");
    if out.len > 0 && out[0] >= 'a' && out[0] <= 'z' { out[0] -= 32; }
    return out;
}

fn detail(a: GemAudit&, key: const u8[:], value: u8[:]) {
    a.details.push(FindingDetail { key, GemDetail.Text { gem_keep(a.bytes, value) } });
}

fn detail(a: GemAudit&, key: const u8[:], value: i64) {
    a.details.push(FindingDetail { key, GemDetail.Number { value } });
}

fn detail(a: GemAudit&, key: const u8[:], values: const u8[:][:]) {
    let first = a.strings.len;
    for value in values { a.strings.push(gem_keep(a.bytes, value)); }
    a.details.push(FindingDetail { key, GemDetail.Texts { a.strings[first..] } });
}

fn detail(a: GemAudit&, key: const u8[:], values: i64[:]) {
    let first = a.numbers.len;
    a.numbers.append(values);
    a.details.push(FindingDetail { key, GemDetail.Numbers { a.numbers[first..] } });
}

fn finding(a: GemAudit&, check: const u8[:], message: u8[:] = "", error: bool = false) {
    a.items.push(GemFinding { check, a.details.len, error });
    if error { a.failed = true; }
    if a.reasons.len > 0 { a.reasons.append("; "); }
    if message.len == 0 { a.reasons.append(finding_label(check)); }
    else { a.reasons.append(message); }
}

fn level_finding(a: GemAudit&, check: const u8[:], levels: i64[:], owner: u8[:] = "") {
    if levels.len == 0 { return; }
    a.finding(check);
    if owner.len > 0 { a.detail("owner", owner); format(a.reasons, " (", owner, ")"); }
    a.detail("levels", levels);
    a.reasons.append(": ");
    for level, i in levels {
        if i > 0 { a.reasons.append(", "); }
        format(a.reasons, level);
    }
}

// A fixed gem has one packed level, keyed by its DAT level, not by tier.
fn check_fixed(a: GemAudit&, levels: GemLevels&, xp: game::Table&, fields: GemField[:]) {
    let n = levels.fixed;
    if n == 0 { return; }
    if levels.primary.get(n) < 0 {
        a.finding("missing_fixed_level", "", true);
        a.detail("level", n);
        return;
    }
    let marker = gem_value(fields, "gem_fixed_level");
    if (n == 1 && marker.len > 0) || (n > 1 && gem_index(marker) != n) {
        a.finding("wrong_fixed_level", "", true);
        a.detail("expected", n);
        a.detail("actual", marker);
        return;
    }
    var packed = GemProgression {};
    if decode_gem(fields, packed).len > 0 || packed.count != 1 {
        a.finding("wrong_level_keys", "", true);
        return;
    }
    let row = levels.requirements.get(n);
    if row < 0 { return; } // check_axes reports missing experience rows.
    let expected = gem_int(xp, row, "Level");
    var position = -1;
    for r, i in packed.rows {
        if r.key != "level_requirement" { continue; }
        if r.table == "gem_static" { position = i; }
        if r.table == "gem_levels" && r.group == n { position = i; break; }
    }
    let actual = if position >= 0 { packed.rows[position].value } else { "" };
    let number, ok = parse_int(actual);
    if !ok || number != expected {
        a.finding("wrong_progression_value", "", true);
        a.detail("field", "level_requirement");
        a.detail("level", n);
        a.detail("expected", expected);
        a.detail("actual", actual);
    }
}

fn check_axes(a: GemAudit&, levels: GemLevels&, tier: i64) {
    // All axes use DAT keys. The first engraving tier does not hide holes in
    // the primary projection, and a fixed gem keeps its original level.
    let leveling = levels.fixed == 0 && !levels.support;
    let floor = if leveling { max(1, tier) } else { 1 };
    var gaps:   i64[>..] = [];
    var xp:     i64[>..] = [];
    var timing: i64[>..] = [];
    var extra:  i64[>..] = [];
    for n in 1..21 {
        let primary = levels.primary.get(n) >= 0;
        let present = levels.timing.get(n) >= 0;
        if levels.fixed == 0 && primary && n > levels.count { gaps.push(n); }
        if n < floor { continue; }
        if leveling && present && !primary { extra.push(n); }
        if !(if levels.fixed > 0 { n == levels.fixed } else { n <= levels.visible }) { continue; }
        if !levels.support && levels.requirements.get(n) < 0 { xp.push(n); }
        if !present { timing.push(n); }
    }
    a.level_finding("unprojected_primary_levels", gaps);
    if levels.visible == 0 && gaps.len == 0 { a.finding("no_primary_progression"); }
    if floor > 1 && floor > levels.visible { a.finding("engraving_tier_outside_projection"); a.detail("tier", floor); }
    a.level_finding("missing_playable_requirements", xp);
    a.level_finding("missing_playable_effect_rows", timing);
    a.level_finding("effect_only_playable_rows", extra);
}

fn sort_names(names: const u8[:][>..]&) {
    sort(names) { x, y => compare(x, y) < 0 };
}

fn is_private(idx: SkillIndex&, key: u8[:]) -> bool {
    let flag = idx.private_stats.get(key);
    if flag { return flag; }
    return false;
}

fn check_evidence(a: GemAudit&, page: SkillPage&, s: SkillData&) {
    for warning in page.warnings {
        a.finding("renderer_warning", warning);
        a.detail("message", warning);
    }
    fn stat_review(code: const u8[:], names: const u8[:][:], prefix: u8[:]) {
        if names.len == 0 { return; }
        var text: u8[>..] = [];
        for key in names { gem_comma(text, key); }
        let message = str(prefix, text);
        a.finding(code, message);
        a.detail("stats", names);
        a.detail("message", message);
    }
    sort_names(page.partial);
    stat_review("partial_translation_inputs", page.partial, "Translation assumed zero for missing inputs: ");
    sort_names(page.missing);
    var unresolved: const u8[:][>..] = [];
    for key in page.missing {
        if !s.index.is_private(key) { unresolved.push(key); }
    }
    stat_review("untranslated_public_stats", unresolved, "Missing translation for public or unresolved stats: ");
}

fn section_text(key: u8[:]) -> bool {
    if !starts_with(key, "skill_section") || !ends_with(key, "_text") { return false; }
    let number = key["skill_section".len..key.len - "_text".len];
    return number.len > 0 && number[0] != '0' && all(number) { gem_is_digit(it) };
}

fn check_description(a: GemAudit&, fields: GemField[:], description: u8[:]) {
    let expected = trim(description);
    let raw = trim(gem_value(fields, "gem_description"));
    var decoded: u8[>..] = [];
    let escaped = find(raw, "{{!}}") >= 0;
    if escaped { format_replaced(decoded, raw, "{{!}}", "|"); }
    let actual = if escaped { decoded[..] } else { raw };
    if actual != expected {
        a.finding("wrong_description", "", true);
        a.detail("expected", expected);
        a.detail("actual", actual);
    } else if expected.len == 0 && !(any(fields) { section_text(it.key) && trim(it.value).len > 0 }) {
        a.finding("no_description");
    }
}

fn check_tooltip(a: GemAudit&, page: SkillPage&, s: SkillData&, pick: GemChoice) {
    let extra, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
    for i in extra.count + 1 {
        let effect = if i == 0 { pick.effect } else { extra.integer(i - 1) };
        if is_command(s, effect) && command_target(s, effect) < 0 {
            a.finding("unresolved_minion_command");
            a.detail("command", gem_text(s.effects, effect, "Id"));
        }
    }
    let fields = page.fields[..];
    if gem_placeholder(gem_value(fields, "name")) { a.finding("unresolved_name_placeholder"); }
    for f in fields {
        if f.key == "advanced_thaumaturgy_stat_text" || f.key == "gem_description" || f.key == "active_skill_name" || starts_with(f.key, "skill_section") || starts_with(f.key, "quality_type") {
            if find(f.value, "[DNT") >= 0 || find(f.value, "[UNUSED") >= 0 || find(f.value, "<<") >= 0 {
                a.finding("unlocalized_tooltip"); break;
            }
        }
    }
    for key, i in ["StatsValuesPermille", "AltStatValuesPermille"] {
        let field = if i == 0 { "quality_type1_stat_text" } else { "advanced_thaumaturgy_stat_text" };
        if gem_value(fields, field).len != 0 { continue; }
        var bonus = false;
        s.index.qualities.rows(pick.effect) { row =>
            let v, valid = gem_list(s.quality, row, key);
            for i in v.count { if !v.missing(i) && v.integer(i) != 0 { bonus = true; } }
        };
        if bonus { a.finding(if i == 0 { "quality_has_no_display_text" } else { "advanced_thaumaturgy_has_no_display_text" }); }
    }
}

// Keep the raw spell and attack values even though they share a wiki key.
// Cost shape is only actionable on levels the player can actually engrave.
fn check_mechanics(a: GemAudit&, s: SkillData&, pick: GemChoice, levels: GemLevels&, tier: i64) {
    let floor = if levels.support || levels.fixed > 0 { 1 } else { max(1, tier) };
    let spells = s.rows.column("SpellCritChance");
    let attacks = s.rows.column("AttackCritChance");
    let types, defined = gem_list(s.effects, pick.effect, "CostTypes");
    let costs = s.timing.column("CostAmounts");
    var unresolved: i64[>..] = [];
    for i in levels.visible {
        let n = levels.gem_level(i);
        let row = levels.primary.get(n);
        let spell = s.rows.cells(row, spells);
        let attack = s.rows.cells(row, attacks);
        if !spell.missing(0) && !attack.missing(0) {
            let x = spell.integer(0);
            let y = attack.integer(0);
            if x != 0 && y != 0 && x != y {
                a.finding("multiple_critical_chances");
                a.detail("level", n);
                a.detail("spell", x);
                a.detail("attack", y);
            }
        }
        let timing = levels.timing.get(n);
        if n < floor || timing < 0 { continue; }
        let amounts, ok = s.timing.list(timing, costs);
        if !ok || !defined || amounts.count != types.count { unresolved.push(n); continue; }
        for j in amounts.count { if amounts.missing(j) { unresolved.push(n); break; } }
    }
    a.level_finding("unresolved_cost_vector", unresolved);
}

fn check_skill(a: GemAudit&, s: SkillData&, pick: GemChoice, levels: GemLevels&, page: SkillPage&) {
    let active = gem_ref(s.effects, pick.effect, "ActiveSkill");
    let description = if active >= 0 { gem_text(s.active, active, "Description") } else { gem_text(s.variants, pick.variant, "SupportText") };
    a.internal = internal_gem(gem_value(page.fields, "skill_id"), description);
    a.reasons.append(a.internal);
    let tier = gem_int(s.skills, pick.gem, "CraftingLevel");
    a.check_fixed(levels, s.xp, page.fields);
    a.check_axes(levels, tier);
    a.check_mechanics(s, pick, levels, tier);
    for gap, i in page.gaps {
        if (any(page.gaps[..i]) { it.owner == gap.owner }) { continue; }
        var missing: i64[>..] = [];
        for other in page.gaps[i..] { if other.owner == gap.owner { missing.push(other.level); } }
        sort(missing) { x, y => x < y };
        a.level_finding("missing_secondary_levels", missing, gem_text(s.sets, gap.owner, "Id"));
    }
    a.check_tooltip(page, s, pick);
    a.check_sections(s, pick, page, levels.stat_set);
    a.check_evidence(page, s);
}

fn check_vectors(a: GemAudit&, evidence: StatEvidence&) {
    if evidence.repeated.len > 0 {
        sort_names(evidence.repeated);
        a.finding("repeated_implicit_flags");
        a.detail("stats", evidence.repeated[..]);
    }
    for gap in evidence.gaps {
        a.finding("unresolved_stat_vector");
        a.detail("field", gap.field);
        a.detail("stats", gap.stats);
        a.detail("values", gap.amounts);
    }
}
