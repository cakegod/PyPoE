// Follow client relationships in source order. The projection deliberately
// caps some level axes and omits unsupported styles. Inspection must not.
import std;
import game from "../game";

fn each_source_row<F>(r: ArchiveReader, links: game::RowLinks&, owner: ArchiveRef, name: const u8[:], column: u8[:]) {
    let table .= r.source_table(name);
    if links.links.len == 0 { links.build(owner.table.data.count, table.data, column); }
    links.rows(owner.row) { id => F(r.capture(ArchiveRef { table, id })); };
}

fn source_length(ref: ArchiveRef, name: u8[:]) -> i64 {
    let values, ok = gem_list(ref.table.data, ref.row, name);
    return if ok { values.count } else { 0 };
}

fn compare_lengths(a: GemArchive&, ref: ArchiveRef, left: const u8[:], right: const u8[:]) {
    let x = ref.source_length(left);
    let y = ref.source_length(right);
    if x != y { a.diagnostics.push(ArchiveDiagnostic.Lengths { ref, left, right, x, y }); }
}

// Unlike GemAxis, these keys can be duplicated, negative, or above level 200.
// Keep each original row and use an ordered set only for the diagnostics.
fn source_axis(r: ArchiveReader, rows: (ArchiveRecord&)[:], key: const u8[:], owner: ArchiveRef) -> i64[>..] {
    var values: i64[>..] = [];
    for row in rows {
        let t .= row.ref.table.data;
        let cell = t.cells(row.ref.row, t.column(key));
        if cell.missing(0) { format(r.error, "Expected integer in ", gem_repr(key), ", got NoneType"); return false from capture_source; }
        values.push(cell.integer(0));
    }
    sort(values) { x, y => x < y };
    var unique: i64[>..] = [];
    let a .= r.archive;
    let at = a.numbers.len;
    for n, i in values {
        if i == 0 || values[i - 1] != n { unique.push(n); }
        else if i == 1 || values[i - 2] != n { a.numbers.push(n); }
    }
    if at != a.numbers.len { a.diagnostics.push(ArchiveDiagnostic.Duplicates { owner, key, a.numbers[at..] }); }
    return unique;
}

fn source_difference(a: GemArchive&, left: i64[:], right: i64[:]) -> i64[:] {
    let start = a.numbers.len;
    var j = 0;
    for n in left {
        while j < right.len && right[j] < n { j++; }
        if j == right.len || right[j] != n { a.numbers.push(n); }
    }
    return a.numbers[start..];
}

fn compare_axes(a: GemArchive&, effect: ArchiveRef, timing: i64[:], primary: i64[:]) {
    let extra = a.source_difference(timing, primary);
    let missing = a.source_difference(primary, timing);
    if extra.len > 0 || missing.len > 0 { a.diagnostics.push(ArchiveDiagnostic.Axes { effect, extra, missing }); }
    var consecutive = 0;
    for n in primary {
        if n <= 0 { continue; }
        if n != consecutive + 1 { break; }
        consecutive++;
    }
    let support = gem_int(effect.table.data, effect.row, "IsSupport") != 0;
    let cap = gem_limit(consecutive, support);
    let first = a.numbers.len;
    for n in primary { if n <= 0 || n > cap { a.numbers.push(n); } }
    if a.numbers.len > first { a.diagnostics.push(ArchiveDiagnostic.Outside { effect, a.numbers[first..] }); }
}

fn capture_effect(r: ArchiveReader, ref: ArchiveRef) {
    if ref.captured() { return; }
    let a .= r.archive;
    let effect .= r.capture(ref);
    effect.each_related("ActiveSkill") { active =>
        let skill .= r.capture(active);
        skill.each_related("WeaponRequirements") { weapon => r.capture(weapon); };
    };
    var timing: (ArchiveRecord&)[>..] = [];
    r.each_source_row(r.index.timings, ref, "GrantedEffectsPerLevel", "GrantedEffect") { row => timing.push(row); };
    let keys = r.source_axis(timing, "Level", ref);
    let costs = ref.source_length("CostTypes");
    for row in timing {
        let amounts = row.ref.source_length("CostAmounts");
        if amounts != costs { a.diagnostics.push(ArchiveDiagnostic.Lengths { row.ref, "CostTypes", "CostAmounts", costs, amounts }); }
    }
    var primary: i64[>..] = [];
    for field in ["StatSet", "AdditionalStatSets"] {
        effect.each_related(field) { owner =>
            r.capture(owner);
            a.compare_lengths(owner, "ConstantStats", "ConstantStatsValues");
            var levels: (ArchiveRecord&)[>..] = [];
            r.each_source_row(r.index.levels, owner, "GrantedEffectStatSetsPerLevel", "StatSet") { row => levels.push(row); };
            let axis = r.source_axis(levels, "GemLevel", ref);
            if field == "StatSet" { primary.append(axis); }
            for level in levels {
                a.compare_lengths(level.ref, "FloatStats", "BaseResolvedValues");
                a.compare_lengths(level.ref, "AdditionalStats", "AdditionalStatsValues");
            }
        };
    }
    a.compare_axes(ref, keys, primary);
    r.each_source_row(r.index.qualities, ref, "GrantedEffectQualityStats", "GrantedEffect") { row =>
        a.compare_lengths(row.ref, "Stats", "StatsValuesPermille");
        a.compare_lengths(row.ref, "AltStats", "AltStatValuesPermille");
    };
}

// Resolve the actions with the same command index used by the renderer.
// The monster tables stay local to command resolution.
fn command_effects(r: ArchiveReader, effects: ArchiveRef[>..]&) {
    var commands: i64[>..] = [];
    for ref in effects {
        if gem_ref(ref.table.data, ref.row, "ActiveSkill") < 0 { continue; }
        r.source_table("ActiveSkills");
        let s = skill_data(r.client, r.index);
        if is_command(s, ref.row) { commands.push(ref.row); }
    }
    if commands.len == 0 { return; }
    r.source_table("GrantedEffectStatSets");
    r.source_table("Stats");
    if r.index.stats.len == 0 && !index_skill_stats(r.client, r.index, r.error) { return false from capture_source; }
    let s = skill_data(r.client, r.index);
    if !r.plan.resolve_commands(s, commands, false, r.error) { return false from capture_source; }
    let granted .= r.source_table("GrantedEffects");
    for id in commands {
        let ref = ArchiveRef { granted, id };
        let target = command_target(s, id);
        if target < 0 { r.archive.diagnostics.push(ArchiveDiagnostic.Command { ref }); continue; }
        let action = ArchiveRef { granted, target };
        r.archive.commands.push(ArchiveCommand { ref, action });
        effects.push(action);
    }
}

fn capture_skill(r: ArchiveReader, skill: ArchiveRecord&) {
    skill.each_related("ItemExperienceType") { xp =>
        r.capture(xp);
        var levels: (ArchiveRecord&)[>..] = [];
        r.each_source_row(r.index.experience, xp, "ItemExperiencePerLevel", "ItemExperienceType") { row => levels.push(row); };
        let keys = r.source_axis(levels, "ItemCurrentLevel", xp);
        if keys.len == 0 { return; }
    };
    r.each_source_row(r.index.supports, skill.ref, "SupportGems", "SkillGem") { support =>
        support.each_related("Family") { family => r.capture(family); };
    };
    skill.each_related("GemEffects") { ref =>
        let variant .= r.capture(ref);
        r.archive.variants.push(ref);
        var effects: ArchiveRef[>..] = [];
        variant.each_related("GrantedEffect") { effect => effects.push(effect); };
        variant.each_related("AdditionalGrantedEffects") { effect => effects.push(effect); };
        r.command_effects(effects);
        for effect in effects { r.capture_effect(effect); }
    };
}
