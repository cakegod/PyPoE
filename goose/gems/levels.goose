import std;
import dictionary;
import game from "../game";

struct GemAxis { rows: i32[201] = [-1; 201], count: i64 = 0, first: i64 = 0 }

fn put(axis: GemAxis&, level: i64, row: i64) -> bool {
    if level <= 0 || level >= axis.rows.len || axis.rows[level] >= 0 { return false; }
    axis.rows[level] = row as i32;
    if axis.count == 0 { axis.first = level; }
    axis.count++;
    return true;
}

fn get(axis: GemAxis&, level: i64) -> i64 {
    return if level > 0 && level < axis.rows.len { axis.rows[level] } else { -1 };
}

fn consecutive(axis: GemAxis&) -> i64 {
    var count = 0;
    while count < axis.count && axis.rows[count + 1] >= 0 { count++; }
    return count;
}

fn gem_limit(count: i64, support: bool) -> i64 {
    return min(count, if support && count < 20 { 1 } else { 20 });
}

root struct SkillIndex {
    attack:        i64                           = -1, spell: i64 = -1, warcry: i64 = -1,
    cleric:        i64[>..]                      = [],
    commands:      dictionary<i64, i64>          = dictionary<i64, i64> {},
    projectiles:   dictionary<const u8[:], i64>  = dictionary<const u8[:], i64> {},
    timings:       game::RowLinks                = game::RowLinks {},
    levels:        game::RowLinks                = game::RowLinks {},
    experience:    game::RowLinks                = game::RowLinks {},
    qualities:     game::RowLinks                = game::RowLinks {},
    supports:      game::RowLinks                = game::RowLinks {},
    text:          u8[>..]                       = [],
    stats:         const u8[:][>..]              = [],
    private_stats: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
}

struct SkillData {
    client:   GemData&,
    index:    SkillIndex&,
    skills:   game::Table,
    variants: game::Table,
    effects:  game::Table,
    active:   game::Table,
    sets:     game::Table,
    rows:     game::Table,
    timing:   game::Table,
    xp:       game::Table,
    types:    game::Table,
    quality:  game::Table,
    costs:    game::Table,
    supports: game::Table,
}

fn load_skills(d: GemData&, choices: GemChoice[:], idx: SkillIndex&, err: u8[>..]&) -> bool {
    let names = ["ActiveSkills", "GrantedEffectStatSets", "GrantedEffectStatSetsPerLevel",
        "GrantedEffectsPerLevel", "Stats", "GemTags", "ItemExperienceTypes", "ItemExperiencePerLevel",
        "CostTypes", "KeywordPopups", "GrantedEffectQualityStats", "GrantedEffectLabels",
        "ActiveSkillWeaponRequirement", "WieldableClasses", "ItemClassCategories", "Projectiles",
        "ActiveSkillType", "SupportGems", "SupportGemFamily", "UncutGemTiers"];
    let effects = gem_table(d, "GrantedEffects");
    let support = any(choices) { it.effect >= 0 && gem_int(effects, it.effect, "IsSupport") != 0 };
    let end = if support { names.len } else { names.len - 3 };
    if !gem_load_tables(d, names[..end], 6, err) { return false; }
    let types = gem_table(d, "ActiveSkillType");
    for i in types.count {
        let id = gem_text(types, i, "Id");
        if id == "Attack" { idx.attack = i; }
        if id == "Spell" { idx.spell = i; }
        if id == "Warcry" { idx.warcry = i; }
    }
    let skills = gem_table(d, "SkillGems");
    let sets = gem_table(d, "GrantedEffectStatSets");
    let xp_types = gem_table(d, "ItemExperienceTypes");
    fn link(rows: game::RowLinks&, n: i64, name: u8[:], column: u8[:]) {
        let t = gem_table(d, name);
        rows.build(n, t, column);
    }
    link(idx.timings, effects.count, "GrantedEffectsPerLevel", "GrantedEffect");
    link(idx.levels, sets.count, "GrantedEffectStatSetsPerLevel", "StatSet");
    link(idx.experience, xp_types.count, "ItemExperiencePerLevel", "ItemExperienceType");
    link(idx.qualities, effects.count, "GrantedEffectQualityStats", "GrantedEffect");
    link(idx.supports, skills.count, "SupportGems", "SkillGem");
    let projectiles = gem_table(d, "Projectiles");
    var shots = game::RowIndex {};
    if projectiles.count > 0 && !shots.build(projectiles, projectiles.column("Id")) {
        err.append("Invalid projectile identifiers."); return false;
    }
    for line in split(embed_file("projectiles.tsv"), '\n') {
        let skill, path, ok = split_once(line, '\t');
        if !ok { continue; }
        let row = shots.lookup(path);
        if row >= 0 { idx.projectiles.insert(skill, gem_int(projectiles, row, "ProjectileSpeed")); }
    }
    let stats = gem_table(d, "Stats");
    let id = stats.column("Id");
    let visible = stats.column("IsPublic");
    for i in stats.count {
        let key, ok = stats.text(i, id);
        if !ok { err.append("Invalid stat identifier."); return false; }
        let stored = gem_keep(idx.text, key);
        idx.stats.push(stored);
        let flag = stats.cells(i, visible);
        // Ambiguous or unresolved IDs must be reviewed even if one row is private.
        let private = !flag.missing(0) && flag.integer(0) == 0 && !idx.private_stats.contains(stored);
        idx.private_stats.insert(stored, private);
    }
    return true;
}

fn skill_data(d: GemData&, idx: SkillIndex&) -> SkillData {
    return SkillData { d, idx, gem_table(d, "SkillGems"), gem_table(d, "GemEffects"), gem_table(d, "GrantedEffects"),
        gem_table(d, "ActiveSkills"), gem_table(d, "GrantedEffectStatSets"), gem_table(d, "GrantedEffectStatSetsPerLevel"),
        gem_table(d, "GrantedEffectsPerLevel"), gem_table(d, "ItemExperiencePerLevel"), gem_table(d, "ItemExperienceTypes"),
        gem_table(d, "GrantedEffectQualityStats"), gem_table(d, "CostTypes"), gem_table(d, "SupportGems") };
}

struct GemLevels {
    timing:       GemAxis = GemAxis {},
    primary:      GemAxis = GemAxis {},
    requirements: GemAxis = GemAxis {},
    stat_set:     i64     = -1,
    support:      bool    = false,
    count:        i64     = 0,
    visible:      i64     = 0,
    first:        i64     = 1,
    fixed:        i64     = 0,
}

fn collect(axis: GemAxis&, links: game::RowLinks&, t: game::Table&, owner: i64, name: u8[:], err: u8[>..]&) -> bool {
    let col = t.column(name);
    links.rows(owner) { row =>
        let value = t.cells(row, col);
        if value.missing(0) || !axis.put(value.integer(0), row) {
            format(err, "Invalid or duplicate ", name, " ", value.integer(0)); return false;
        }
    };
    return true;
}

fn empty_gem_level(t: game::Table&, row: i64) -> bool {
    for name in ["FloatStats", "AdditionalStats", "AdditionalFlags"] {
        let values, ok = gem_list(t, row, name);
        if !ok || values.count > 0 { return false; }
    }
    for name in ["BaseMultiplier", "SpellCritChance", "AttackCritChance"] {
        if gem_int(t, row, name) != 0 { return false; }
    }
    return true;
}

fn join(levels: GemLevels&, s: SkillData&, pick: GemChoice, err: u8[>..]&) -> bool {
    let effect = pick.effect;
    let xp = gem_ref(s.skills, pick.gem, "ItemExperienceType");
    levels.stat_set = gem_ref(s.effects, effect, "StatSet");
    if levels.stat_set < 0 || levels.stat_set >= s.sets.count {
        format(err, gem_text(s.effects, effect, "Id"), ": missing primary stat set"); return false;
    }
    levels.support = gem_int(s.effects, effect, "IsSupport") != 0;
    if !levels.timing.collect(s.index.timings, s.timing, effect, "Level", err)
        || !levels.primary.collect(s.index.levels, s.rows, levels.stat_set, "GemLevel", err)
        || !levels.requirements.collect(s.index.experience, s.xp, xp, "ItemCurrentLevel", err) { return false; }
    let n = levels.requirements.first;
    if !levels.support && levels.requirements.count == 1 && n <= 20 && levels.timing.get(n) >= 0 {
        let kind = gem_text(s.types, xp, "Id");
        if n == 1 && kind == "GemProgressionSingleLevel" && levels.primary.get(1) >= 0 { levels.fixed = 1; }
        if kind == str("FixedLevel", n) && levels.timing.count == 1 && levels.primary.count == 1 {
            if levels.primary.get(n) >= 0 { levels.fixed = n; }
            // Hydra's only row is a level-one placeholder without scaling data.
            else if levels.primary.first == 1 && empty_gem_level(s.rows, levels.primary.get(1)) {
                levels.primary.rows[n] = levels.primary.rows[1];
                levels.primary.rows[1] = -1;
                levels.fixed = n;
            }
        }
    }
    levels.count = if levels.fixed > 0 { 1 } else { levels.primary.consecutive() };
    levels.visible = gem_limit(levels.count, levels.support);
    let tier = gem_int(s.skills, pick.gem, "CraftingLevel");
    if !levels.support && levels.fixed == 0 && tier > 1 && tier <= levels.visible { levels.first = tier; }
    return true;
}

fn gem_level(levels: GemLevels&, i: i64) -> i64 {
    return if levels.fixed > 0 { levels.fixed } else { i + 1 };
}

fn scaled_gem_number(n: i64, divisor: i64) -> u8[>..] {
    var out: u8[>..] = [];
    let value = n as f64 / divisor;
    game::stat_number(out, game::StatNumber { value }, value);
    return out;
}

fn gem_property(p: GemProgression&, store: u8[>..]&, level: i64, name: u8[:], value: u8[:]) -> GemRow& {
    return p.rows.push(GemRow { if level == 0 { "gem_static" } else { "gem_levels" }, level, 0, name, gem_keep(store, value) });
}

struct SkillColumn { source: const u8[:], name: const u8[:], scale: i64 = 1, bonus: i64 = 0, stats: bool = false }

fn gem_mechanics(s: SkillData&, pick: GemChoice, levels: GemLevels&, p: GemProgression&, store: u8[>..]&, err: u8[>..]&) -> bool {
    p.count = levels.visible;
    if levels.fixed > 1 { p.fixed = levels.fixed; }
    let costs, defined = gem_list(s.effects, pick.effect, "CostTypes");
    if defined && costs.count > 0 {
        var ids: u8[>..] = [];
        for i in costs.count {
            let id = gem_text(s.costs, costs.integer(i), "Id");
            if id.len == 0 { err.append("Unknown skill cost type."); return false; }
            if i > 0 { ids.push(','); }
            ids.append(id);
        }
        p.gem_property(store, 0, "cost_types", ids);
    }
    if p.count == 0 { return true; }
    let weights = [gem_int(s.skills, pick.gem, "StrengthRequirementPercent"), gem_int(s.skills, pick.gem, "DexterityRequirementPercent"), gem_int(s.skills, pick.gem, "IntelligenceRequirementPercent")];
    let requirements = ["strength_requirement", "dexterity_requirement", "intelligence_requirement"];
    if !levels.support {
        for i in levels.visible {
            let n = levels.gem_level(i);
            let row = levels.requirements.get(n);
            if row < 0 { continue; }
            let need = gem_int(s.xp, row, "Level");
            p.gem_property(store, n, "level_requirement", str(need));
            for weight, k in weights {
                if weight > 0 { p.gem_property(store, n, requirements[k], str(game::requirement(2, need, weight, false))); }
            }
        }
    }
    let columns = [
        SkillColumn { "CostMultiplier", "cost_multiplier" }, SkillColumn { "StoredUses", "stored_uses" },
        SkillColumn { "Cooldown", "cooldown", 1000 }, SkillColumn { "VaalSouls", "vaal_souls_requirement" },
        SkillColumn { "VaalStoredUses", "vaal_stored_uses" }, SkillColumn { "SoulGainPreventionDuration", "vaal_soul_gain_prevention_time", 1000 },
        SkillColumn { "SpellCritChance", "critical_strike_chance", 100, 0, true },
        SkillColumn { "AttackCritChance", "critical_strike_chance", 100, 0, true },
        SkillColumn { "BaseMultiplier", "damage_multiplier", 100, 10000, true },
        SkillColumn { "AttackSpeedMultiplier", "attack_speed_multiplier", 1, 100 },
        SkillColumn { "Reservation", "spirit_reservation_flat" }, SkillColumn { "AttackTime", "attack_time", 1000 },
        SkillColumn { "CostAmounts", "cost_amounts" },
    ];
    // Both crit columns map to one wiki field. Remember the actual row
    // (static or level 1..20) so the second value can replace it in place.
    var critical: GemRow?[21] = [null; 21];
    // Classify over all client levels, including levels above the visible cap.
    for field in columns {
        if field.source == "CostMultiplier" && !levels.support { continue; }
        let t = if field.stats { s.rows } else { s.timing };
        let col = t.column(field.source);
        if col.size == 0 { continue; }
        var values: game::Cells[>..] = [];
        var common = true;
        for i in levels.count {
            let n = levels.gem_level(i);
            let row = if field.stats { levels.primary.get(n) } else { levels.timing.get(n) };
            let cells, ok = t.values(row, col);
            if !ok && row >= 0 { format(err, "Invalid ", field.source, " at level ", n); return false; }
            if i > 0 && (row < 0 || values[0].data != cells.data) { common = false; }
            values.push(cells);
        }
        for i in (if common { 1 } else { levels.visible }) {
            let cells = values[i];
            if cells.missing(0) { continue; }
            let n = if common { 0 } else { levels.gem_level(i) };
            if col.many {
                var amounts: u8[>..] = [];
                for j in cells.count {
                    if cells.missing(j) { err.append("Invalid cost amount."); return false; }
                    if j > 0 { amounts.push(','); }
                    format(amounts, cells.integer(j));
                }
                p.gem_property(store, n, field.name, amounts);
            } else {
                let v = cells.integer(0);
                if v == 0 && field.bonus == 0 && field.source != "CostMultiplier" { continue; }
                let text = scaled_gem_number(v + field.bonus, field.scale);
                if field.name == "critical_strike_chance" {
                    let prior .= critical[n];
                    if prior { prior.value = gem_keep(store, text); }
                    else { critical[n] .= p.gem_property(store, n, field.name, text); }
                } else { p.gem_property(store, n, field.name, text); }
            }
        }
    }
    return true;
}
