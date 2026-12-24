import profiling from "../profiling";
import game from "../game";
import gems from "../gems";
import storage from "../storage";
import std;

// Keep the raw DAT scale. A level axis is local to one effect or stat set.
struct SampleRow { level: i64, row: i64 }
fn samples(index: game::RowLinks&, owner: i64, t: game::Table&, field: u8[:]) -> SampleRow[>..] {
    var result: SampleRow[>..] = [];
    let col = t.column(field);
    index.rows(owner) { row => let c = t.cells(row, col); result.push(SampleRow { c.integer(0), row }); };
    sort(result) { a, b => a.level < b.level };
    return result;
}
fn scalar_curve(f: profiling::Facts&, kind: u8[:], id: u8[:], t: game::Table&, rows: SampleRow[:], key: u8[:]) {
    let col = t.column(key); if col.size == 0 { return; }
    var values = profiling::LevelSeries {};
    for r in rows {
        let cell = t.cells(r.row, col); if !cell.missing(0) { values.point(r.level, cell.integer(0)); }
    }
    values.flush(f, kind, id, key);
}
fn refs_at(t: game::Table&, row: i64, key: u8[:]) -> game::Cells {
    let cells, ok = gem_list(t, row, key); if !ok { abort(key); }
    return cells;
}
fn skill_facts(f: profiling::Facts&, s: SkillData&) {
    let types = gem_table(s.client, "ActiveSkillType");
    let weapons = gem_table(s.client, "WieldableClasses");
    let items = gem_table(s.client, "ItemClasses");
    let reqs = gem_table(s.client, "ActiveSkillWeaponRequirement");
    fn stat_id(n: i64) -> const u8[:] {
        if n < 0 || n >= s.index.stats.len { abort("stat reference"); }
        return s.index.stats[n];
    }
    let tags = gem_table(s.client, "GemTags");
    for row in tags.count {
        let name = gem_text(tags, row, "Id");
        for field in ["LocalLevelStat", "LocalQualityStat", "GlobalSpellLevelStat"] {
            let stat = gem_ref(tags, row, field);
            if stat >= 0 { f.fact_link("GemTag", name, field, "Stat", stat_id(stat)); }
        }
    }
    var topics = profiling::TopicRules {}; topics.load_topics();
    for row in types.count {
        let stat = gem_ref(types, row, "FlagStat"); let name = gem_text(types, row, "Id");
        if stat >= 0 { f.fact_link("Mechanic", name, "FlagStat", "Stat", stat_id(stat)); }
        topics.topic_link(f, "Mechanic", name);
    }
    for name in s.index.stats { topics.topic_link(f, "Stat", name); }
    fn pairs(kind: u8[:], id: u8[:], t: game::Table&, row: i64, field: u8[:], amounts: u8[:]) {
        let ids = refs_at(t, row, field); let vals = refs_at(t, row, amounts);
        if ids.count != vals.count { f.note(kind, id, "incomplete", field); }
        for i in ids.count {
            if ids.missing(i) { continue; }
            let stat = stat_id(ids.integer(i)); f.fact_link(kind, id, field, "Stat", stat);
            if i < vals.count && !vals.missing(i) { f.note(kind, id, str(amounts, " ", stat), str(vals.integer(i))); }
        }
    }
    for effect in s.effects.count {
        let id = gem_text(s.effects, effect, "Id"); if id.len == 0 { continue; }
        let active = gem_ref(s.effects, effect, "ActiveSkill");
        fn typed(t: game::Table&, row: i64, field: u8[:]) {
            let list = refs_at(t, row, field);
            for i in list.count {
                if list.missing(i) { continue; }
                let name = gem_text(types, list.integer(i), "Id");
                f.fact_link("Skill", id, str(field, " ", i + 1), "Mechanic", name);
            }
        }
        fn restriction(t: game::Table&, row: i64, field: u8[:]) {
            let list = refs_at(t, row, field);
            for i in list.count {
                if list.missing(i) { continue; }
                let item = gem_ref(weapons, list.integer(i), "ItemClass");
                if item >= 0 { f.fact_link("Skill", id, field, "WeaponClass", gem_text(items, item, "Id")); }
            }
        }
        if active >= 0 {
            for field in ["Input_Stats", "Output_Stats", "SecondarySkillSpecificStats"] {
                let refs = refs_at(s.active, active, field);
                for i in refs.count { if !refs.missing(i) { f.fact_link("Skill", id, field, "Stat", stat_id(refs.integer(i))); } }
            }
            f.note("Skill", id, "name", gem_text(s.active, active, "DisplayedName"));
            for key in ["ActiveSkillTypes", "MinionActiveSkillTypes"] { typed(s.active, active, key); }
            let req = gem_ref(s.active, active, "WeaponRequirements");
            if req >= 0 { restriction(reqs, req, "WieldableClasses"); }
        }
        for key in ["AllowedActiveSkillTypes", "AddedActiveSkillTypes", "ExcludedActiveSkillTypes", "AddedMinionActiveSkillTypes"] { typed(s.effects, effect, key); }
        restriction(s.effects, effect, "SupportWeaponRestrictions");
        for key in ["IsSupport", "SupportsGemsOnly", "CannotBeSupported", "IgnoreMinionTypes"] {
            if gem_int(s.effects, effect, key) != 0 { f.note("Skill", id, key, "true"); }
        }
        let primary = gem_ref(s.effects, effect, "StatSet");
        if primary >= 0 { f.fact_link("Skill", id, "primary", "StatSet", gem_text(s.sets, primary, "Id")); }
        let extra = refs_at(s.effects, effect, "AdditionalStatSets");
        for i in extra.count {
            if !extra.missing(i) { f.fact_link("Skill", id, str("secondary ", i + 1), "StatSet", gem_text(s.sets, extra.integer(i), "Id")); }
        }
        s.index.qualities.rows(effect) { row =>
            pairs("Skill", id, s.quality, row, "Stats", "StatsValuesPermille");
            pairs("Skill", id, s.quality, row, "AltStats", "AltStatValuesPermille");
            for key in ["ApplyToStatSets", "AltApplyToStatSets"] {
                let sets = refs_at(s.quality, row, key);
                for i in sets.count { f.note("Skill", id, key, str(sets.integer(i))); }
            }
            for key in ["AddTypes", "AddMinionTypes"] { typed(s.quality, row, key); }
        };
        let rows = samples(s.index.timings, effect, s.timing, "Level");
        for key in ["Cooldown", "CostMultiplier", "StoredUses", "AttackSpeedMultiplier", "Reservation", "AttackTime", "VaalSouls", "VaalStoredUses", "SoulGainPreventionDuration"] {
            scalar_curve(f, "Skill", id, s.timing, rows, key);
        }
        let costs = refs_at(s.effects, effect, "CostTypes");
        for i in costs.count {
            if costs.missing(i) { continue; }
            let name = gem_text(s.costs, costs.integer(i), "Id");
            f.fact_link("Skill", id, "cost", "Resource", name);
            var curve = profiling::LevelSeries {};
            for r in rows {
                let amounts = refs_at(s.timing, r.row, "CostAmounts");
                if i < amounts.count && !amounts.missing(i) { curve.point(r.level, amounts.integer(i)); }
            }
            curve.flush(f, "Skill", id, str("Cost ", name));
        }
    }
    for set in s.sets.count {
        let id = gem_text(s.sets, set, "Id"); if id.len == 0 { continue; }
        pairs("StatSet", id, s.sets, set, "ConstantStats", "ConstantStatsValues");
        for key in ["ImplicitStats", "IgnoredStats"] {
            let list = refs_at(s.sets, set, key);
            for i in list.count { if !list.missing(i) { f.fact_link("StatSet", id, key, "Stat", stat_id(list.integer(i))); } }
        }
        for key in ["BaseEffectiveness", "IncrementalEffectiveness", "DamageIncrementalEffectiveness"] {
            let cell = s.sets.cells(set, s.sets.column(key)); let value, ok = cell.number(0);
            if ok { f.note("StatSet", id, key, str(value)); }
        }
        let rows = samples(s.index.levels, set, s.rows, "GemLevel");
        for key in ["BaseMultiplier", "SpellCritChance", "AttackCritChance"] { scalar_curve(f, "StatSet", id, s.rows, rows, key); }
        for field, lane in ["FloatStats", "AdditionalStats", "AdditionalFlags", "GrantedEffects"] {
            let col = s.rows.column(field); let value_col = s.rows.column(if lane == 0 { "BaseResolvedValues" } else { "AdditionalStatsValues" });
            var keys: i64[>..] = []; var points: LevelPoint[>..] = [];
            for r in rows {
                let list, ok = s.rows.list(r.row, col); if !ok { abort(field); }
                if list.count == 0 { continue; }
                var values = list;
                if lane < 2 {
                    let v, valid = s.rows.list(r.row, value_col); if !valid { abort(field); }
                    values = v;
                    if v.count != list.count { f.note("StatSet", id, "incomplete", str(field, " ", r.level)); }
                }
                for i in list.count {
                    if list.missing(i) || (lane < 2 && (i >= values.count || values.missing(i))) { continue; }
                    let n = list.integer(i); if !contains(keys, n) { keys.push(n); }
                    points.push(LevelPoint { n, r.level, if lane < 2 { values.integer(i) } else { 1 } });
                }
            }
            for n in keys {
                let key = if lane == 3 { gem_text(s.effects, n, "Id") } else { str(stat_id(n)) };
                f.fact_link("StatSet", id, field, if lane == 3 { "Skill" } else { "Stat" }, key);
                var curve = profiling::LevelSeries {};
                for p in points { if p.key == n { curve.point(p.level, p.value); } }
                curve.flush(f, "StatSet", id, str(field, " ", key));
            }
        }
    }
}
struct LevelPoint { key: i64, level: i64, value: i64 }
// A SkillGemSupports row points to base items, not a particular effect.
// Keep suggestions separate from the graph: they must not influence the
// predicted type rules or propagate unrelated support changes to an article.
fn client_supports(skills: game::Table&, base: game::Table&, table: game::Table&, patch: u8[:], prefix: u8[:]) {
    if table.width == 0 { abort("SkillGemSupports"); }
    var names: u8[][>..] = []; var ids: const u8[:][>..] = [];
    for i in skills.count {
        let b = gem_ref(skills, i, "BaseItemType");
        if b < 0 || b >= base.count { abort("SkillGems.BaseItemType"); }
        ids.push(names.push(gem_text(base, b, "Id"))[..]);
    }
    var data = str("patch\tbase\tsupport\n");
    for row in table.count {
        let id = gem_ref(table, row, "SkillGem"); let list = refs_at(table, row, "Supports");
        if id < 0 || id >= ids.len { abort("SkillGemSupports.SkillGem"); }
        for i in list.count {
            let target = list.integer(i); if list.missing(i) || target < 0 || target >= ids.len { abort("SkillGemSupports.Supports"); }
            format(data, patch, "\t", ids[id], "\t", ids[target], "\n");
        }
    }
    if !write_file(str(prefix, ".suggestions.tsv"), data) { abort(prefix); }
}
