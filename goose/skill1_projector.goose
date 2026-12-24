import std;
import game from "./game";
import skill1_data;
import skill1_stats;
import skill1_quality;

// Standalone skills use the first matching GemEffects row (primary, secondary,
// hardmode, then hardmode-secondary). Gem item variants may explicitly supply
// another cap while sharing the same effect and progression projection.
root struct Skill1Origins {
    variant: i32[>..] = [], gem: i32[>..] = [], xp: i32[>..] = [],
}
fn skill1_origins(o: Skill1Origins&, effects: game::Table&, variants: game::Table&, gems: game::Table&, xp: game::Table&) {
    o.variant.resize(effects.count, -1); o.gem.resize(variants.count, -1);
    o.xp.resize(gems.count, 1);
    for key in ["GrantedEffect", "GrantedEffect2", "GrantedEffectHardmode", "GrantedEffect2Hardmode"] {
        let col = variants.column(key);
        for row in variants.count {
            let effect = linked(variants, row, col);
            if effect >= 0 && effect < o.variant.len && o.variant[effect] < 0 { o.variant[effect] = row as i32; }
        }
    }
    let exp = xp.column("ItemExperienceType"); let for_gem = gems.column("ItemExperienceType");
    let members = gems.column("GemVariants");
    var counts: i32[>..] = [];
    for row in xp.count {
        let group = linked(xp, row, exp); if group < 0 { continue; }
        if group >= xp.count { fail("Invalid gem experience reference."); }
        if group >= counts.len { counts.resize(group + 1, 0); }
        counts[group]++;
    }
    for row in gems.count {
        let group = linked(gems, row, for_gem);
        if group >= 0 && group < counts.len { o.xp[row] = max(1, counts[group]); }
        let xs, ok = gems.list(row, members); if !ok { fail("Invalid GemVariants list."); }
        for j in xs.count {
            if xs.missing(j) { continue; }
            let v = xs.integer(j);
            if v < 0 || v >= o.gem.len { fail("Invalid gem variant reference."); }
            if o.gem[v] < 0 { o.gem[v] = row as i32; }
        }
    }
}
fn skill1_cap(o: Skill1Origins&, effect: i64, count: i64) -> i64 {
    let v = o.variant[effect];
    if v >= 0 && o.gem[v] >= 0 { return min(count, o.xp[o.gem[v]]); }
    return count;
}
fn skill1_header<Put>(effect_rows: game::Table&, active_rows: game::Table&, variants: game::Table&, classes: game::Table&, links: game::Links&, effect: i64, variant: i64, cap: i64) -> bool {
    let active = reference(effect_rows, effect, "ActiveSkill");
    var desc = str("");
    if active >= 0 { desc = text_at(active_rows, active, "Description"); }
    if desc.len == 0 && variant >= 0 { desc = text_at(variants, variant, "SupportText"); }
    if desc.len > 0 {
        var lines = str(""); gem_line(lines, desc); Put("gem_description", links.keywords(lines, true));
    }
    if active >= 0 {
        let name = text_at(active_rows, active, "DisplayedName"); if name.len > 0 { Put("active_skill_name", name); }
        let weapons = linked_ids(classes, list_at(active_rows, active, "WeaponRestriction_ItemClassesKeys"));
        if weapons.len > 0 { Put("item_class_id_restriction", weapons); }
    }
    Put("skill_id", text_at(effect_rows, effect, "Id"));
    let support = integer_at(effect_rows, effect, "IsSupport") != 0;
    if support { Put("is_support", "True"); } else { let ms = integer_at(effect_rows, effect, "CastTime"); let seconds = scaled_gem_number(ms, 1000); if ms % 1000 == 0 { seconds.append(".0"); } Put("cast_time", seconds); }
    let letter = text_at(effect_rows, effect, "SupportGemLetter"); if letter.len > 0 { Put("support_gem_letter", letter); }
    let attr = integer_at(effect_rows, effect, "Attribute");
    let names = ["strength", "dexterity", "intelligence"];
    if attr >= 1 && attr <= 3 { Put("primary_attribute", names[attr - 1]); }
    else if attr != 4 { fail(str("Invalid PoE 1 attribute ", attr)); }
    if cap > 1 { Put("max_level", str(cap)); }
    return support;
}

// A projection may be staged by either caller. False returns a diagnostic,
// never a page which looks complete after a source error.
fn skill1_effect<Put>(c: Skill1Context&, effect: i64, cap: i64, err: u8[>..]&) -> bool {
    let set = reference(c.t[0], effect, "StatSet1");
    var axis: Skill1Level[>..] = [];
    if !skill1_levels(c.axes, effect, set, c.t[3], c.t[4], axis) { err.append("Invalid or missing skill level axis"); return false; }
    let visible = if cap > 0 { min(cap, axis.len) } else { skill1_cap(c.origins, effect, axis.len) };
    let file = skill1_csd(c, effect, err); if file < 0 { return false; }
    var samples = SkillSamples {}; var groups = SkillGroups {};
    var rows: i64[>..] = []; for level in axis { rows.push(level.stats); }
    var evidence = StatEvidence {};
    if !sample_stat_rows(c.t[2], c.t[4], c.stat_names, set, rows, samples, err, evidence, rows.len, false) { return false; }
    var duration: f64[>..] = []; for sample in samples.rows { duration.push(skill_value(sample, "base_skill_effect_duration") as f64); }
    var mechanics = Skill1Mechanics {}; if !skill1_prepare_mechanics(mechanics, axis[..], c.t[3], c.t[4], c.t[8], duration[..], err) { return false; }
    skill_groups(c.book, file, samples.rows[..], groups);
    var fixed: const u8[:][>..] = []; var changing: const u8[:][>..] = [];
    for group in groups.items { for id in group.ids {
        if group.changing { changing.push(id); } else { fixed.push(id); }
    } }
    let support = skill1_header(c.t[0], c.t[1], c.t[10], c.t[6], c.links, effect, c.origins.variant[effect], visible, Put);
    if !skill1_quality(c.book, file, c.links, c.t[5], c.qualities, c.stat_names, effect, err, Put) { return false; }
    for step in axis.len + 1 {
        if step > 0 {
            let lv = axis[step - 1]; let prefix = str("level", step);
            let left = c.t[3].cells(lv.effect, c.t[3].column("PlayerLevelReq"));
            let right = c.t[4].cells(lv.stats, c.t[4].column("PlayerLevelReq"));
            let a, ok1 = left.number(0); let b, ok2 = right.number(0);
            if !ok1 || !ok2 { err.append("Invalid player level requirement"); return false; }
            Put(prefix, str(lv.number)); Put(str(prefix, "_level_requirement"), skill1_n(max(a, b)));
        }
        skill1_mechanical_fields(mechanics, support, step, Put);
        skill1_stat_fields(c, samples, groups, fixed[..], changing[..], file, visible, step, err, Put); if err.len > 0 { return false; }
    }
    let active = reference(c.t[0], effect, "ActiveSkill");
    if active >= 0 {
        let base = reference(c.t[1], active, "TransfigureBase");
        if base >= 0 && text_at(c.t[1], base, "Icon_DDSFile") == text_at(c.t[1], active, "Icon_DDSFile") {
            let name = text_at(c.t[1], base, "DisplayedName"); if name != text_at(c.t[1], active, "DisplayedName") { Put("skill_icon", name); }
        }
    }
    return true;
}
