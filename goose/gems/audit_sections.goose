import std;

// Compare complete tooltip lines. A shared substring, in particular a damage
// value, cannot account for another hit's description.
fn section_body(text: u8[:]) -> u8[>..] {
    var lines: u8[>..] = [];
    format_replaced(lines, text, "<br>", "\n");
    var out: u8[>..] = [];
    for line, i in split(trim(lines), '\n') {
        if i > 0 { out.push('\n'); }
        out.append(trim(line));
    }
    return out;
}

fn control_only(s: SkillData&, owner: i64, primary: bool) -> bool {
    var has_rows = false;
    s.index.levels.rows(owner) { row =>
        has_rows = true;
        for key in ["FloatStats", "AdditionalStats"] {
            let ids, ok = gem_list(s.rows, row, key);
            if !ok || ids.count > 0 { return false; }
        }
    };
    if !has_rows { return false; }
    let flags, ok = gem_list(s.sets, owner, "ImplicitStats");
    if !ok { return false; }
    for i in flags.count {
        let n = flags.integer(i);
        if n < 0 || n >= s.index.stats.len { return false; }
        let id = s.index.stats[n];
        if s.index.is_private(id) { continue; }
        if !(any(["disable_all_skill_indicators", "ignore_talisman_inherent_form_restriction",
            "projectile_uses_contact_direction", "projectile_uses_contact_position", "skill_unusable"]) { it == id }) { return false; }
    }
    let ids, valid = gem_list(s.sets, owner, "ConstantStats");
    let values, found = gem_list(s.sets, owner, "ConstantStatsValues");
    if !valid || !found || ids.count != values.count { return false; }
    for i in ids.count {
        let n = ids.integer(i);
        if n < 0 || n >= s.index.stats.len { return false; }
        let id = s.index.stats[n];
        if primary && id == "main_hand_weapon_range_+" && s.index.is_private(id) { continue; }
        if id == "support_%_chance_to_trigger_forward_sword_on_attack_hit" && values.integer(i) == 100 { continue; }
        if !(any(["skill_disabled_unless_cloned", "skill_desired_amount_override",
            "movement_speed_+%_final_while_performing_action", "movement_speed_acceleration_+%_per_second_while_performing_action",
            "movement_speed_while_performing_action_locked_duration_%"]) { it == id }) { return false; }
    }
    return true;
}

struct SectionBlock { name: const u8[:], text: const u8[:] }

fn check_repeated(a: GemAudit&, sections: SectionBlock[:], sources: SectionSource[:]) {
    if sections.len < 2 { return; }
    var shared:   i64[>..]         = [];
    var repeated: const u8[:][>..] = [];
    for section, i in sections {
        for line in split(section.text, '\n') {
            if line.len == 0 { continue; }
            for other, j in sections[..i] {
                if !(any(split(other.text, '\n')) { it == line }) { continue; }
                if !contains(shared, j) { shared.push(j); }
                if !contains(shared, i) { shared.push(i); }
                if !contains(repeated, line) { repeated.push(line); }
            }
        }
    }
    // A projectile and its explosion may legitimately share damage lines.
    for id, i in shared {
        let part = sections[id];
        if part.name.len > 0 &&
            !(any(shared[..i]) { other => sections[other].name == part.name || sections[other].text == part.text }) &&
            (any(sources) { it.text == part.text }) { continue; }
        sort_names(repeated);
        a.finding("repeated_section_lines");
        a.detail("lines", repeated);
        return;
    }
}

fn section_contains(body: u8[:], text: u8[:]) -> bool {
    if text.len == 0 { return false; }
    for c, i in body {
        if i > 0 && body[i - 1] != '\n' { continue; }
        let end = i + text.len;
        if starts_with(body[i..], text) && (end == body.len || body[end] == '\n') { return true; }
    }
    return false;
}

fn check_sections(a: GemAudit&, s: SkillData&, pick: GemChoice, page: SkillPage&, primary: i64) {
    var owners: i64[>..] = [];
    fn add_owner(owner: i64) {
        if owner >= 0 && !contains(owners, owner) && !hidden_set(s, owner) { owners.push(owner); }
    }
    let extra, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
    for i in extra.count + 1 {
        if i > 0 && extra.missing(i - 1) { continue; }
        let granted = if i == 0 { pick.effect } else { extra.integer(i - 1) };
        add_owner(gem_ref(s.effects, granted, "StatSet"));
        let more, valid = gem_list(s.effects, granted, "AdditionalStatSets");
        for j in more.count { if !more.missing(j) { add_owner(more.integer(j)); } }
    }
    var bytes:    u8[>..]           = [];
    var sections: SectionBlock[>..] = [];
    for f in page.fields {
        if !starts_with(f.key, "skill_section") || !ends_with(f.key, "_text") { continue; }
        let name = gem_value(page.fields, str(f.key[..f.key.len - 4], "name"));
        sections.push(SectionBlock { gem_keep(bytes, gem_fold(trim(name))), gem_keep(bytes, section_body(f.value)) });
    }
    if sections.len < 2 && owners.len < 2 { return; }
    var sources: SectionSource[>..] = [];
    for source in page.sources { sources.push(SectionSource { source.owner, gem_keep(bytes, section_body(source.text)) }); }
    a.check_repeated(sections, sources);
    if owners.len <= 1 || owners.len <= sections.len { return; }
    var names:   const u8[:][>..] = [];
    var missing: const u8[:][>..] = [];
    for owner in owners {
        let name = gem_keep(bytes, gem_text(s.sets, owner, "Id"));
        names.push(name);
        var found = false;
        for source in sources {
            if owner != source.owner { continue; }
            if source.text.len == 0 { found = control_only(s, owner, owner == primary); }
            else { found = any(sections) { section_contains(it.text, source.text) }; }
            if found { break; }
        }
        if !found { missing.push(name); }
    }
    if missing.len > 0 {
        sort_names(names);
        sort_names(missing);
        a.finding("fewer_sections_than_stat_owners");
        a.detail("owners", names);
        a.detail("unaccounted_owners", missing);
        a.detail("sections", sections.len);
    }
}
