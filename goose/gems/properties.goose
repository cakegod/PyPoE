import std;
import game from "../game";

fn skill_fill(pattern: u8[:], first: u8[:], second: u8[:] = "") -> u8[>..] {
    var a: u8[>..] = [];
    format_replaced(a, pattern, "{0}", first);
    var out: u8[>..] = [];
    if second.len == 0 { out.append(a); } else { format_replaced(out, a, "{1}", second); }
    return out;
}

fn cost_span(first: i64, last: i64, scale: i64) -> u8[>..] {
    fn amount(n: i64) -> u8[>..] {
        let v = n as f64 / scale;
        var text: u8[>..] = [];
        game::stat_number(text, game::StatNumber { v, 2, false }, v);
        return text;
    }
    let low = amount(first);
    let high = amount(last);
    if low == high { return str(low); }
    return str("(", low, "-", high, ")");
}

fn skill_property(s: SkillData&, out: u8[>..]&, key: u8[:], value: u8[:]) {
    if value.len == 0 { return; }
    let label = skill_string(s, str("ItemDisplaySkillGem", key));
    if label.len > 0 { gem_line(out, str(label, ": ", value)); }
}

fn effect_costs(s: SkillData&, effect: i64, low: i64, high: i64, command: bool, out: u8[>..]&) {
    if low < 0 || high < 0 { return; }
    let costs, ok = gem_list(s.effects, effect, "CostTypes");
    let a, first_ok = gem_list(s.timing, low, "CostAmounts");
    let b, last_ok = gem_list(s.timing, high, "CostAmounts");
    if ok && first_ok && last_ok {
        for i in min(costs.count, min(a.count, b.count)) {
            if costs.missing(i) || a.missing(i) || b.missing(i) { continue; }
            let cost = costs.integer(i);
            let scale = gem_int(s.costs, cost, "Divisor");
            if scale == 0 { continue; }
            let value = cost_span(a.integer(i), b.integer(i), scale);
            skill_property(s, out, "ManaCost", skill_fill(gem_text(s.costs, cost, "FormatText"), value));
        }
    }
    if command { return; }
    let col = s.timing.column("CostMultiplier");
    let x = s.timing.cells(low, col);
    let y = s.timing.cells(high, col);
    let first = if x.missing(0) { 100 } else { x.integer(0) };
    let last = if y.missing(0) { 100 } else { y.integer(0) };
    if first != 100 || last != 100 { skill_property(s, out, "CostMultiplier", str(skill_span(first, last), "%")); }
    let start = gem_int(s.timing, low, "Cooldown");
    let end = gem_int(s.timing, high, "Cooldown");
    if start == 0 && end == 0 { return; }
    let seconds = skill_span(start, end, 1000);
    let uses = gem_int(s.timing, low, "StoredUses");
    let max_uses = gem_int(s.timing, high, "StoredUses");
    let key = if max(uses, max_uses) > 1 { "ItemDisplaySkillGemCooldownValueCount" } else { "ItemDisplaySkillGemCooldownValue" };
    skill_property(s, out, "CooldownTime", skill_fill(skill_string(s, key), seconds, skill_span(uses, max_uses)));
}

struct SkillKinds { attack: bool = false, spell: bool = false, warcry: bool = false }

fn skill_kinds(s: SkillData&, active: i64) -> SkillKinds {
    var kinds = SkillKinds {};
    if active < 0 { return kinds; }
    let refs, ok = gem_list(s.active, active, "ActiveSkillTypes");
    for i in refs.count {
        let n = refs.integer(i);
        if n == s.index.attack { kinds.attack = true; }
        if n == s.index.spell { kinds.spell = true; }
        if n == s.index.warcry { kinds.warcry = true; }
    }
    return kinds;
}

fn skill_property_time(s: SkillData&, cast: i64, kinds: SkillKinds, out: u8[>..]&) {
    if cast < 0 || !(kinds.spell || kinds.warcry) { return; }
    let key = if kinds.spell { "CastTime" } else { "UseTime" };
    if cast == 0 { skill_property(s, out, key, skill_string(s, "SkillIsInstant")); }
    else { skill_property(s, out, key, skill_fill(skill_string(s, "ItemDisplaySkillGemCastTimeValue"), scaled_gem_number(cast, 1000))); }
}

fn skill_attack(s: SkillData&, low: i64, high: i64, first: i64, last: i64, out: u8[>..]&) {
    if low >= 0 && high >= 0 {
        let a = gem_int(s.timing, low, "AttackTime");
        let b = gem_int(s.timing, high, "AttackTime");
        if a != 0 || b != 0 {
            skill_property(s, out, "AttackTimeOverride", skill_fill(skill_string(s, "ItemDisplaySkillGemCastTimeValue"), skill_span(a, b, 1000)));
        }
        let x = gem_int(s.timing, low, "AttackSpeedMultiplier");
        let y = gem_int(s.timing, high, "AttackSpeedMultiplier");
        if x != 0 || y != 0 {
            skill_property(s, out, "AttackSpeedMultiplier", skill_fill(skill_string(s, "PercentageOfBase"), skill_span(x + 100, y + 100)));
        }
    }
    let a = gem_int(s.rows, first, "BaseMultiplier");
    let b = gem_int(s.rows, last, "BaseMultiplier");
    if a != 0 || b != 0 {
        skill_property(s, out, "AttackDamageEffectiveness", skill_fill(skill_string(s, "PercentageOfBase"), skill_span(a + 10000, b + 10000, 100)));
    }
}

fn effect_properties(s: SkillData&, effect: i64, rows: i64[:], out: u8[>..]&, err: u8[>..]&, command: bool = false, copied: bool = false, parent: i64 = -1) {
    var first = -1;
    var last = -1;
    for row in rows {
        if row < 0 { continue; }
        if first < 0 { first = row; }
        last = row;
    }
    if first < 0 { return; }
    let a = gem_int(s.rows, first, "GemLevel");
    let b = gem_int(s.rows, last, "GemLevel");
    var timing = GemAxis {};
    if !timing.collect(s.index.timings, s.timing, effect, "Level", err) { return; }
    let low = timing.get(a);
    let high = timing.get(b);
    if copied {
        let label = skill_string(s, "Level");
        if label.len > 0 { gem_line(out, str(label, ": ", skill_span(a, b))); }
        gem_line(out, skill_string(s, "ItemDisplaySkillGemLevelWillCopyGemLevelFromParent"));
    }
    effect_costs(s, effect, low, high, command, out);
    if command { return; }
    let active = gem_ref(s.effects, effect, "ActiveSkill");
    if active >= 0 {
        var kinds = skill_kinds(s, active);
        if kinds.attack { skill_attack(s, low, high, first, last, out); }
        if !kinds.spell && !kinds.warcry && parent >= 0 { kinds = skill_kinds(s, parent); }
        skill_property_time(s, gem_int(s.effects, effect, "CastTime"), kinds, out);
        for key in ["SpellCritChance", "AttackCritChance"] {
            let x = gem_int(s.rows, first, key);
            let y = gem_int(s.rows, last, key);
            if x != 0 || y != 0 { skill_property(s, out, "CriticalStrikeChance", str(skill_span(x, y, 100), "%")); break; }
        }
    }
    if s.client.lang == "English" {
        let speed = s.index.projectiles.get(gem_text(s.effects, effect, "Id"));
        if speed { if speed != 0 { gem_line(out, str("Projectile Speed: ", scaled_gem_number(speed, 100), " metres per second")); } }
    }
}
