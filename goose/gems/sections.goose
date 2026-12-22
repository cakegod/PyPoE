import std;
import game from "../game";

struct SkillSection { name: const u8[:], text: const u8[:], support: bool }
struct SectionGap { owner: i64, level: i64 }
struct SectionSource { owner: i64, text: const u8[:] }

root struct SkillSections {
    bytes:    u8[>..]           = [],
    items:    SkillSection[>..] = [],
    ends:     i64[>..]          = [],
    seen:     i64[>..]          = [],
    duration: const u8[:][>..]  = [],
}

fn add(parts: SkillSections&, name: u8[:], text: u8[:], support: bool = false) {
    if text.len > 0 { parts.items.push(SkillSection { gem_keep(parts.bytes, name), gem_keep(parts.bytes, text), support }); }
}

fn finish_group(parts: SkillSections&) { parts.ends.push(parts.items.len); }

fn group_start(parts: SkillSections&, i: i64) -> i64 { return if i == 0 { 0 } else { parts.ends[i - 1] }; }

fn same_sections(parts: SkillSections&, a: i64, b: i64) -> bool {
    let first = parts.group_start(a);
    let second = parts.group_start(b);
    if parts.ends[a] - first != parts.ends[b] - second { return false; }
    for i in parts.ends[a] - first {
        let x = parts.items[first + i];
        let y = parts.items[second + i];
        if x.name != y.name || x.text != y.text || x.support != y.support { return false; }
    }
    return true;
}

// The client orders effects. All hits of each effect move together.
fn display_order(parts: SkillSections&, order: i64[:], out: i64[>..]&) {
    var valid = order.len > 0;
    for id, i in order {
        if id < 0 || id >= parts.ends.len || contains(order[..i], id) { valid = false; break; }
    }
    fn append_group(i: i64) {
        for j in parts.group_start(i)..parts.ends[i] { out.push(j); }
    }
    if valid { for id in order { append_group(id); } }
    for i in parts.ends.len {
        if valid && (any(order) { id => parts.same_sections(i, id) }) { continue; }
        append_group(i);
    }
}

fn section_suffix(text: u8[:]) -> const u8[:] {
    for token in ["(<<support_context_attack>>)", "(<<support_context_spell>>)", "([Matching|A])", "([Matching|S])"] {
        if ends_with(text, token) { return text[text.len - token.len..]; }
    }
    return text[..0];
}

fn section_name(name: u8[:], fallback: u8[:]) -> u8[>..] {
    if name.len == 0 { return str(fallback); }
    let suffix = section_suffix(fallback);
    if suffix.len > 0 && section_suffix(name).len == 0 { return str(name, " ", suffix); }
    return str(name);
}

fn section_label(raw: u8[:], spell: u8[:], attack: u8[:]) -> u8[>..] {
    var full:   u8[>..] = [];
    var tokens: u8[>..] = [];
    format_replaced(full, raw, "[Matching|S]", "<<support_context_spell>>");
    format_replaced(tokens, full, "[Matching|A]", "<<support_context_attack>>");
    var out: u8[>..] = [];
    var i = 0;
    while i < tokens.len {
        if tokens[i] == '(' && i > 0 && !is_space(tokens[i - 1]) && starts_with(tokens[i + 1..], "<<support_context_") { out.push(' '); }
        if spell.len > 0 && starts_with(tokens[i..], "<<support_context_spell>>") { out.append(spell); i += "<<support_context_spell>>".len; }
        else if attack.len > 0 && starts_with(tokens[i..], "<<support_context_attack>>") { out.append(attack); i += "<<support_context_attack>>".len; }
        else { out.push(tokens[i]); i++; }
    }
    return out;
}

fn skill_span(first: i64, last: i64, scale: i64 = 1) -> u8[>..] {
    if first == last { return scaled_gem_number(first, scale); }
    return str("(", scaled_gem_number(first, scale), "-", scaled_gem_number(last, scale), ")");
}

fn weapon_stat(id: u8[:]) -> bool {
    return starts_with(id, "main_hand_weapon_minimum_") || starts_with(id, "main_hand_weapon_maximum_") ||
        (any(["base_number_of_projectiles", "display_skill_hits_with_both_weapons_when_dual_wielding",
            "active_skill_damage_+%_final_while_dual_wielding", "active_skill_attack_speed_+%_final_while_dual_wielding",
            "attack_speed_modifiers_apply_to_over_time_cost"]) { it == id });
}

fn primary_body(page: SkillPage&, effect: u8[:], lang: u8[:], hint: u8[:]) -> u8[>..] {
    var body = page.summary[..];
    if effect == "SupportManaFlareTwoPlayer" && starts_with(body, "[DNT-UNUSED] ") { body = body["[DNT-UNUSED] ".len..]; }
    var out = str(hint);
    let single = lang == "English" && (any(page.progression.rows) { it.group == 0 && it.key == "base_number_of_projectiles" && it.value == "1" });
    if single {
        let first, rest, found = split_once(body, "<br>");
        gem_line(out, first);
        gem_line(out, "Fires 1 [Projectile]");
        if found { gem_line(out, rest); }
    } else { gem_line(out, body); }
    return out;
}

struct SkillView {
    data:    SkillData&,
    book:    game::Descriptions&,
    links:   game::Links&,
    effect:  i64,
    file:    i64,
    title:   const u8[:],
    primary: const u8[:],
    meta:    bool,
}

fn remember(page: SkillPage&, owner: i64, text: u8[:]) {
    page.sources.push(SectionSource { owner, gem_keep(page.bytes, text) });
}

fn section_gap(page: SkillPage&, owner: i64, level: i64) {
    if !(any(page.gaps) { it.owner == owner && it.level == level }) { page.gaps.push(SectionGap { owner, level }); }
}

fn section_rows(v: SkillView&, page: SkillPage&, owner: i64, axis: GemAxis&, levels: i64[:]) -> i64[>..] {
    var rows: i64[>..] = [];
    let check = axis.count > 0 && !hidden_set(v.data, owner);
    for level in levels {
        let row = axis.get(level);
        if check && row < 0 { page.section_gap(owner, level); }
        rows.push(row);
    }
    return rows;
}

fn set_label(s: SkillData&, owner: i64, fallback: u8[:]) -> u8[>..] {
    let labels = gem_table(s.client, "GrantedEffectLabels");
    let row = gem_ref(s.sets, owner, "Label");
    let name = gem_text(labels, row, "Text");
    return section_name(name, fallback);
}

fn section_hit(s: SkillData&, rows: i64[:], parents: i64[:], attack: bool, out: u8[>..]&) {
    if rows.len == 0 || (!attack && parents.len == 0) { return; }
    let first = rows[0];
    let last = rows[rows.len - 1];
    if first < 0 || last < 0 { return; }
    if parents.len > 0 && parents[0] >= 0 && parents[parents.len - 1] >= 0 {
        for key in ["SpellCritChance", "AttackCritChance"] {
            var a = gem_int(s.rows, first, key);
            var b = gem_int(s.rows, last, key);
            if a == 0 && b == 0 { continue; }
            a += gem_int(s.rows, parents[0], key);
            b += gem_int(s.rows, parents[parents.len - 1], key);
            if a < 0 || b < 0 { continue; }
            let label = skill_string(s, "ItemDisplaySkillGemCriticalStrikeChance");
            if label.len > 0 { gem_line(out, str(label, ": ", skill_span(a, b, 100), "%")); }
            break;
        }
    }
    let a = gem_int(s.rows, first, "BaseMultiplier");
    let b = gem_int(s.rows, last, "BaseMultiplier");
    if attack || a != 0 || b != 0 {
        let label = skill_string(s, "ItemDisplaySkillGemAttackDamageEffectiveness");
        if label.len > 0 { gem_line(out, str(label, ": ", skill_span(10000 + a, 10000 + b, 100), "%")); }
    }
}

fn describes(book: game::Descriptions&, file: i64, id: u8[:]) -> bool {
    var hits: i64[>..] = [];
    book.lookup_groups(file, id, false, hits);
    return hits.len > 0;
}

fn section_stats(v: SkillView&, page: SkillPage&, file: i64, samples: SkillSamples&, inherited: game::Stat[:][:], attack: bool, child: bool, out: u8[>..]&) -> bool {
    var ranges: game::Stat[>..] = [];
    let local = section_ranges(samples.rows, inherited, samples.ignored, ranges);
    let spell = inherited.len > 0 && (any(inherited[0]) { starts_with(it.id, "spell_minimum_base_") });
    let duration = "base_skill_effect_duration";
    var borrowed = false;
    var one = false;
    var layers: i64[>..] = [];
    skill_layers(v.book, file, layers);
    var hits:   i64[>..] = [];
    var groups: i64[>..] = [];
    for stat, i in ranges {
        if i >= local {
            if stat.id == duration && child && file != v.file && stat.low == stat.high &&
               !describes(v.book, v.file, duration) && describes(v.book, file, duration) &&
               (all(inherited) { skill_value(it, duration) == stat.low }) { borrowed = true; }
            else if !spell && !(attack && weapon_stat(stat.id)) { continue; }
        }
        if stat.id == "base_number_of_projectiles" && stat.low == 1 && stat.high == 1 { one = true; }
        hits.clear();
        v.book.lookup_groups(file, game::stat_alias(stat.id), false, hits);
        for id in hits { if !contains(groups, id) { groups.push(id); } }
    }
    sort(groups) { a, b => skill_order(v.book, layers, a) < skill_order(v.book, layers, b) };
    var translated = false;
    for id in groups {
        let ids = v.book.groups[id].ids;
        partial_inputs(page, ids, ranges);
        let text = gem_stat_line(v.book, id, ranges, page.error, false, true);
        if text.len > 0 && borrowed && ids.len == 1 && ids[0] == duration {
            var lo: i64[>..] = [];
            var hi: i64[>..] = [];
            let rule, missing = game::select_rule(v.book.groups[id], ranges, false, lo, hi);
            translated = contains(rule.template, '{');
        }
        gem_line(out, text);
    }
    if one && v.data.client.lang == "English" { gem_line(out, "Fires 1 [Projectile]"); }
    return translated;
}

struct SectionRequest {
    owner:     i64,
    file:      i64,
    rows:      i64[:],
    parents:   i64[:],
    inherited: game::Stat[:][:],
    label:     const u8[:],
    lead:      const u8[:] = "",
    child:     bool        = false,
    support:   bool        = false,
}

fn render_section(v: SkillView&, page: SkillPage&, parts: SkillSections&, r: SectionRequest, samples: SkillSamples&) {
    let attack = gem_int(v.data.sets, r.owner, "UseSetAttackMulti") != 0;
    var body = str(r.lead);
    section_hit(v.data, r.rows, r.parents, attack, body);
    let has_duration = section_stats(v, page, r.file, samples, r.inherited, attack, r.child, body);
    let text = v.links.keywords(body, false);
    if r.rows.len > 0 && (all(r.rows) { it >= 0 }) { page.remember(r.owner, text); }
    if text.len == 0 { return; }
    let label = set_label(v.data, r.owner, r.label);
    if r.child && label.len == 0 && (any(split(v.primary, "<br>")) { it == text }) { return; }
    parts.add(label, text, r.support);
    if has_duration { parts.duration.push(parts.items[parts.items.len - 1].text); }
}

fn render_children(v: SkillView&, page: SkillPage&, parts: SkillSections&, effect: i64, file: i64, levels: i64[:], parent_rows: i64[:], parents: game::Stat[:][:], label: u8[:], child: bool, support: bool) {
    let sets, ok = gem_list(v.data.effects, effect, "AdditionalStatSets");
    if !ok { page.error.append("Invalid additional stat sets."); return; }
    for i in sets.count {
        let owner = sets.integer(i);
        if sets.missing(i) || hidden_set(v.data, owner) || contains(parts.seen, owner) { continue; }
        parts.seen.push(owner);
        var axis = GemAxis {};
        if !axis.collect(v.data.index.levels, v.data.rows, owner, "GemLevel", page.error) { return; }
        let rows = section_rows(v, page, owner, axis, levels);
        var samples = SkillSamples {};
        if !sample_rows(v.data, owner, rows, samples, page.error) { return; }
        let local = if support || gem_ref(v.data.effects, effect, "ActiveSkill") < 0 { file } else { skill_file(v.data, effect, v.book, i + 1) };
        let request = SectionRequest { owner, local, rows, parent_rows, parents, label, "", child, support };
        render_section(v, page, parts, request, samples);
        if page.error.len > 0 { return; }
    }
}

fn section_tag(s: SkillData&, links: game::Links&, id: u8[:]) -> u8[>..] {
    let tags = gem_table(s.client, "GemTags");
    let col = tags.column("Id");
    for i in tags.count {
        let key, ok = tags.text(i, col);
        if ok && key == id { return links.keywords(gem_text(tags, i, "Name"), false, true); }
    }
    return str("");
}

fn write_section(v: SkillView&, page: SkillPage&, n: i64, label: u8[:], text: u8[:], support: bool) {
    let prefix = str("skill_section", n, "_");
    if starts_with(label, "[DNT") || starts_with(label, "[UNUSED") {
        page.note_stat(page.warnings, str("Client marks section ", n, " label as internal: ", label));
    } else if label.len > 0 {
        if find(label, "<<support_context_") >= 0 || find(label, "[Matching|") >= 0 {
            page.field(str(prefix, "name"), section_label(label, section_tag(v.data, v.links, "spell"), section_tag(v.data, v.links, "attack")));
        } else { page.field(str(prefix, "name"), label); }
    }
    if support { page.field(str(prefix, "kind"), "support"); }
    var body: u8[>..] = [];
    format_replaced(body, text, "<br>", "\n");
    page.field(str(prefix, "text"), body);
}

fn write_sections(v: SkillView&, page: SkillPage&, parts: SkillSections&, sorted: i64[:]) {
    let items = parts.items[..];
    if (any(sorted) { id => contains(parts.duration, items[id].text) }) {
        for key, i in page.missing {
            if key == "base_skill_effect_duration" { remove_at(page.missing, i); break; }
        }
    }
    if sorted.len > 1 && (all(sorted) { id => items[id].name.len == 0 }) {
        var merged: u8[>..] = [];
        for id in sorted { gem_line(merged, items[id].text); }
        v.write_section(page, 1, v.title, merged, false);
        return;
    }
    for id, i in sorted {
        let part = items[id];
        let flat = sorted.len == 1 && part.text == v.primary;
        v.write_section(page, i + 1, if flat { "" } else { part.name }, part.text, !flat && part.support);
    }
}

fn granted_sections(v: SkillView&, page: SkillPage&, parts: SkillSections&, effect: i64, levels: i64[:]) {
    let s .= v.data;
    let owner = gem_ref(s.effects, effect, "StatSet");
    if owner < 0 { return; }
    let active = gem_ref(s.effects, effect, "ActiveSkill");
    let is_support = gem_int(s.effects, effect, "IsSupport") != 0;
    let support = is_support && v.meta;
    var file = if active >= 0 { skill_file(s, effect, v.book) } else { v.file };
    if support { file = v.book.source("Data/StatDescriptions/meta_gem_stat_descriptions.csd"); }
    if file < 0 { format(page.error, "Missing description file for ", gem_text(s.effects, effect, "Id")); return; }
    var label = gem_text(s.active, active, "DisplayedName");
    if support { label.clear(); label.append("Support"); }
    else if label == str("[DNT-UNUSED] ", v.title) { label.clear(); label.append(v.title); }
    var axis = GemAxis {};
    if !axis.collect(s.index.levels, s.rows, owner, "GemLevel", page.error) { return; }
    var own: i64[>..] = [];
    if active >= 0 && !is_support && gem_int(s.effects, v.effect, "IsSupport") != 0 {
        let count = min(20, axis.consecutive());
        if count > 0 {
            var last = count;
            for n in 1..21 { if axis.get(n) >= 0 { last = n; } }
            for n in 1..last + 1 { if axis.get(n) < 0 { page.section_gap(owner, n); } }
            if count > 1 { for i in count { own.push(i + 1); } }
        }
    }
    let keys = if own.len > 0 { own[..] } else { levels };
    let rows = section_rows(v, page, owner, axis, keys);
    var samples = SkillSamples {};
    if !sample_rows(s, owner, rows, samples, page.error) { return; }
    if !hidden_set(s, owner) && !contains(parts.seen, owner) {
        parts.seen.push(owner);
        var lead: u8[>..] = [];
        let copied = keys != levels;
        if support { effect_properties(s, effect, rows, lead, page.error, false, copied); }
        else if active >= 0 && !is_support && command_target(s, effect) < 0 {
            let main = gem_ref(s.effects, v.effect, "ActiveSkill");
            effect_properties(s, effect, rows, lead, page.error, false, copied, main);
            let description = gem_text(s.active, active, "Description");
            if description.len > 0 && !starts_with(description, "[DNT") && description != gem_text(s.active, main, "Description") { gem_line(lead, description); }
        }
        let request = SectionRequest { owner, file, rows, rows[..0], samples.rows[..0], label, lead, false, support };
        render_section(v, page, parts, request, samples);
    }
    render_children(v, page, parts, effect, file, keys, rows, samples.rows, label, false, support);
}

fn skill_sections(page: SkillPage&, s: SkillData&, pick: GemChoice, levels: GemLevels&, book: game::Descriptions&, links: game::Links&, visible: game::Stat[:][:]) -> bool {
    let effect = pick.effect;
    let id = gem_text(s.effects, effect, "Id");
    var hint: u8[>..] = [];
    if levels.support && levels.visible == 20 { hint.append(skill_string(s, "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent")); }
    let primary = links.keywords(primary_body(page, id, s.client.lang, hint), false);
    let meta = gem_int(s.skills, pick.gem, "GemType") == 2;
    let title = gem_value(page.fields, "name");
    let file = skill_file(s, effect, book);
    var parts = SkillSections {};
    let v = SkillView { s, book, links, effect, file, title, primary, meta };
    let extra, ok = gem_list(s.variants, pick.variant, "AdditionalGrantedEffects");
    let sets, valid = gem_list(s.effects, effect, "AdditionalStatSets");
    if !ok || !valid { page.error.append("Invalid additional skill data."); return false; }
    if sets.count == 0 && extra.count == 0 && command_target(s, effect) < 0 && id != "SummonSkeletalClericsPlayer" {
        if primary.len > 0 { v.write_section(page, 1, "", primary, false); }
        return true;
    }
    let active = gem_ref(s.effects, effect, "ActiveSkill");
    var fallback: u8[>..] = [];
    if levels.support && s.client.lang == "English" { fallback.append("Support"); }
    else if meta && active >= 0 { fallback.append(gem_text(s.active, active, "DisplayedName")); }
    else { fallback.append(title); }
    let owner = levels.stat_set;
    page.remember(owner, primary);
    parts.seen.push(owner);
    parts.add(set_label(s, owner, fallback), primary);
    var keys: i64[>..] = [];
    var rows: i64[>..] = [];
    for i in levels.first - 1..levels.visible {
        let level = levels.gem_level(i);
        let row = levels.primary.get(level);
        // Secondary joins follow the actual stat row. A fixed item's level
        // can differ from its empty level-one stat set (Hydra).
        keys.push(gem_int(s.rows, row, "GemLevel"));
        rows.push(row);
    }
    render_children(v, page, parts, effect, file, keys, rows, visible, "", true, false);
    parts.finish_group();
    for i in extra.count {
        if !extra.missing(i) { granted_sections(v, page, parts, extra.integer(i), keys); }
        if page.error.len > 0 { return false; }
        parts.finish_group();
    }
    let order, has_order = gem_list(s.variants, pick.variant, "GrantedEffectDisplayOrder");
    var requested: i64[>..] = [];
    if has_order { for j in order.count { if !order.missing(j) { requested.push(order.integer(j)); } } }
    var sorted: i64[>..] = [];
    parts.display_order(requested, sorted);
    for i in extra.count + 1 {
        if i > 0 && extra.missing(i - 1) { continue; }
        let source = if i == 0 { effect } else { extra.integer(i - 1) };
        let target = command_target(s, source);
        if target < 0 { continue; }
        if i > 0 { action_cost(v, page, parts, sorted, source, keys); }
        action_sections(v, page, parts, sorted, target, keys[0], i == 0);
    }
    if id == "SummonSkeletalClericsPlayer" {
        for target in s.index.cleric { action_sections(v, page, parts, sorted, target, keys[0], false); }
    }
    if page.error.len > 0 { return false; }
    write_sections(v, page, parts, sorted);
    return page.error.len == 0;
}
