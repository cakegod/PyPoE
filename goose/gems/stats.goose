import std;
import game from "../game";

fn skill_value(stats: game::Stat[:], key: u8[:]) -> i64 {
    for stat in stats { if stat.id == key { return stat.low; } }
    return 0;
}

// A window appends one level directly to the shared store. Merge only with
// this level's prefix, since earlier slices already belong to other levels.
struct StatWindow { values: game::Stat[>..]&, first: i64 }
struct StatGap { field: const u8[:], stats: i64, amounts: i64 }
root struct StatEvidence {
    repeated: const u8[:][>..] = [],
    gaps:     StatGap[>..]     = [],
}

fn add_skill_stat(row: StatWindow, key: const u8[:], value: i64, flag: bool = false) -> bool {
    for &s in row.values[row.first..] {
        if s.id != key { continue; }
        if !flag { s.low += value; s.high = s.low; }
        return false;
    }
    row.values.push(game::Stat { key, value, value });
    return true;
}

// DAT references and amounts are positional. Zip first, then skip null IDs.
// Only the primary projection has a review channel for incomplete vectors.
fn skill_pairs(row: StatWindow, field: const u8[:], ids: game::Cells, values: game::Cells, names: const u8[:][:], evidence: StatEvidence? = null) -> bool {
    var gap = ids.count != values.count;
    if gap && evidence == null { return false; }
    for i in min(ids.count, values.count) {
        if ids.missing(i) { gap = true; continue; }
        let k = ids.integer(i);
        if k < 0 || k >= names.len || values.missing(i) { return false; }
        row.add_skill_stat(names[k], values.integer(i));
    }
    if gap && evidence { evidence.gaps.push(StatGap { field, ids.count, values.count }); }
    return true;
}

root struct SkillSamples {
    values:  game::Stat[>..]    = [],
    rows:    game::Stat[:][>..] = [],
    ignored: const u8[:][>..]   = [],
}

fn base_stats(s: SkillData&, stat_set: i64, base: game::Stat[>..]&, ignored: const u8[:][>..]&, err: u8[>..]&, evidence: StatEvidence? = null) -> bool {
    return base_stat_rows(s.sets, s.index.stats[..], stat_set, base, ignored, err, evidence, true);
}

fn base_stat_rows(sets: game::Table&, names: const u8[:][:], stat_set: i64, base: game::Stat[>..]&, ignored: const u8[:][>..]&, err: u8[>..]&, evidence: StatEvidence?, ignored_column: bool) -> bool {
    let row = StatWindow { base, 0 };
    for key in ["ImplicitStats", "IgnoredStats"] {
        if key == "IgnoredStats" && !ignored_column { continue; }
        let ids, ok = gem_list(sets, stat_set, key);
        if !ok { format(err, "Invalid ", key); return false; }
        for i in ids.count {
            if ids.missing(i) { continue; }
            let n = ids.integer(i);
            if n < 0 || n >= names.len { format(err, "Invalid ", key, " stat ", n); return false; }
            if key == "IgnoredStats" { ignored.push(names[n]); continue; }
            if !row.add_skill_stat(names[n], 1, true) && evidence {
                if !(any(evidence.repeated) { it == names[n] }) { evidence.repeated.push(names[n]); }
            }
        }
    }
    let ids, good = gem_list(sets, stat_set, "ConstantStats");
    let values, ok = gem_list(sets, stat_set, "ConstantStatsValues");
    if !good || !ok || !row.skill_pairs("ConstantStats", ids, values, names, evidence) { err.append("Invalid constant stat slots."); return false; }
    return true;
}

fn sample_stats(s: SkillData&, levels: GemLevels&, samples: SkillSamples&, evidence: StatEvidence&, err: u8[>..]&) -> bool {
    var rows: i64[>..] = [];
    for i in levels.count { rows.push(levels.primary.get(levels.gem_level(i))); }
    return sample_rows(s, levels.stat_set, rows, samples, err, evidence, levels.visible);
}

fn sample_rows(s: SkillData&, stat_set: i64, rows: i64[:], samples: SkillSamples&, err: u8[>..]&, evidence: StatEvidence? = null, visible: i64 = 0) -> bool {
    return sample_stat_rows(s.sets, s.rows, s.index.stats[..], stat_set, rows, samples, err, evidence, visible, true);
}

fn sample_stat_rows(sets: game::Table&, values: game::Table&, names: const u8[:][:], stat_set: i64, rows: i64[:], samples: SkillSamples&, err: u8[>..]&, evidence: StatEvidence?, visible: i64, ignored_column: bool) -> bool {
    var base: game::Stat[>..] = [];
    if !base_stat_rows(sets, names, stat_set, base, samples.ignored, err, evidence, ignored_column) { return false; }
    let floating = values.column("FloatStats");
    let resolved = values.column("BaseResolvedValues");
    let extra = values.column("AdditionalStats");
    let amounts = values.column("AdditionalStatsValues");
    for row, i in rows {
        let target = StatWindow { samples.values, samples.values.len };
        samples.values.append(base);
        if row >= 0 {
            let a, a_ok = values.list(row, floating);
            let b, b_ok = values.list(row, resolved);
            let c, c_ok = values.list(row, extra);
            let d, d_ok = values.list(row, amounts);
            var review: StatEvidence? = null;
            if i < visible { review .= evidence; }
            if !a_ok || !b_ok || !c_ok || !d_ok || !target.skill_pairs("FloatStats", a, b, names, review) || !target.skill_pairs("AdditionalStats", c, d, names, review) {
                format(err, "Invalid stat slots in stat-set row ", row); return false;
            }
        }
        samples.rows.push(samples.values[target.first..]);
    }
    return true;
}

// The leading entries are local tags. Inherited-only values are available
// to compound descriptions but never select additional lines.
fn section_ranges(rows: game::Stat[:][:], parents: game::Stat[:][:], ignored: const u8[:][:], out: game::Stat[>..]&) -> i64 {
    if rows.len == 0 { return 0; }
    if parents.len > 0 && parents.len != rows.len { abort("skill levels are not aligned"); }
    var keys: const u8[:][>..] = [];
    for row in rows { for stat in row { if stat.low != 0 && !contains(keys, stat.id) { keys.push(stat.id); } } }
    let local = keys.len;
    for row in parents { for stat in row { if !contains(keys, stat.id) { keys.push(stat.id); } } }
    var count = 0;
    for key, i in keys {
        let inherit = parents.len > 0 && !contains(ignored, key);
        fn total(j: i64) -> i64 {
            return skill_value(rows[j], key) + (if inherit { skill_value(parents[j], key) } else { 0 });
        }
        var a = total(0);
        var b = total(rows.len - 1);
        if a == 0 && b == 0 {
            for j in 1..max(1, rows.len - 1) {
                let v = total(j);
                if v == 0 { continue; }
                if a == 0 { a = v; }
                b = v;
            }
            if a == 0 { continue; }
        }
        out.push(game::Stat { key, a, b });
        if i < local { count++; }
    }
    return count;
}

struct SkillGroup { entry: i64, key: const u8[:], ids: const u8[:][:], order: i64, changing: bool }
root struct SkillGroups {
    items:   SkillGroup[>..]  = [],
    names:   u8[>..]          = [],
    single:  const u8[:][>..] = [],
    missing: const u8[:][>..] = [],
    partial: const u8[:][>..] = [],
}

recursive fn skill_layers(book: game::Descriptions&, file: i64, chain: i64[>..]&, depth: i64 = 0) {
    if file < 0 || depth > 64 || contains(chain, file) { return; }
    for path in book.files[file].includes { skill_layers(book, book.source(path), chain, depth + 1); }
    chain.push(file);
}

fn skill_order(book: game::Descriptions&, layers: i64[:], hit: i64) -> i64 {
    var order = 0;
    for layer in layers {
        let source = book.files[layer];
        if hit >= source.first && hit < source.stop { return order + hit - source.first; }
        order += source.stop - source.first;
    }
    return order;
}

fn skill_groups(book: game::Descriptions&, file: i64, rows: game::Stat[:][:], groups: SkillGroups&) {
    var layers: i64[>..] = [];
    skill_layers(book, file, layers);
    var seen: const u8[:][>..] = [];
    var hits: i64[>..]         = [];
    for row in rows {
        for stat in row {
            if stat.low == 0 || contains(seen, stat.id) { continue; }
            seen.push(stat.id);
            let id = game::stat_alias(stat.id);
            hits.clear();
            let suppressed = book.lookup_groups(file, id, false, hits);
            if hits.len == 0 {
                if !suppressed { groups.missing.push(id); }
                let index = groups.single.len;
                groups.single.push(id);
                groups.items.push(SkillGroup { -1, id, groups.single[index..], -1, false });
            }
            for hit in hits {
                if (any(groups.items) { it.entry == hit }) { continue; }
                let ids = book.groups[hit].ids;
                let order = skill_order(book, layers, hit);
                let start = groups.names.len;
                for name, j in ids {
                    if j > 0 { groups.names.append("__"); }
                    groups.names.append(name);
                }
                groups.items.push(SkillGroup { hit, groups.names[start..], ids, order, false });
            }
        }
    }
    for &group in groups.items {
        for id in group.ids {
            let initial = skill_value(rows[0], id);
            for row in rows {
                if skill_value(row, id) != initial { group.changing = true; }
                if group.ids.len > 1 && !(any(row) { it.id == id }) && !contains(groups.partial, id)
                    && (any(group.ids) { key => skill_value(row, key) != 0 }) { groups.partial.push(id); }
            }
        }
    }
    sort(groups.items) { a, b => if a.order != b.order { a.order < b.order } else { compare(a.key, b.key) < 0 } };
}

fn gem_stat_line(book: game::Descriptions&, entry: i64, stats: game::Stat[:], err: u8[>..]&, quality: bool = false, progression: bool = false, quality_mask: u64 = 0, standard_quality: bool = false) -> u8[>..] {
    if entry < 0 { return str(""); }
    var low:  i64[>..] = [];
    var high: i64[>..] = [];
    let rule, missing = game::select_rule(book.groups[entry], stats, quality, low, high, quality_mask);
    if rule.bounds.len == 0 { return str(""); }
    let text, valid = game::render_stat(rule.template, rule.modifiers, low, high, false, missing, progression, [], quality_mask, standard_quality);
    if !valid { format(err, "Unsupported translation for ", book.groups[entry].ids[0], " (", rule.modifiers, ")"); return str(""); }
    return text;
}

root struct SkillPage {
    fields:      GemField[>..]      = [],
    bytes:       u8[>..]            = [],
    progression: GemProgression     = GemProgression {},
    summary:     u8[>..]            = [],
    missing:     const u8[:][>..]   = [],
    partial:     const u8[:][>..]   = [],
    warnings:    const u8[:][>..]   = [],
    gaps:        SectionGap[>..]    = [],
    sources:     SectionSource[>..] = [],
    error:       u8[>..]            = [],
}

fn field(page: SkillPage&, key: u8[:], value: u8[:]) {
    page.fields.push(GemField { gem_keep(page.bytes, key), gem_keep(page.bytes, value) });
}

fn field(page: SkillPage&, key: u8[:], value: i64) { page.field(key, str(value)); }

fn pack(page: SkillPage&) -> bool {
    let bad = pack_gem(page.progression, page.fields, page.bytes);
    if bad.len > 0 { format(page.error, "Invalid ", bad, " in gem progression."); return false; }
    return true;
}

fn gem_line(out: u8[>..]&, text: u8[:]) {
    if text.len == 0 { return; }
    if out.len > 0 { out.append("<br>"); }
    for c in text {
        if c == '\n' { out.append("<br>"); }
        else if c != '\r' { out.push(c); }
    }
}

fn note_stat(page: SkillPage&, ids: const u8[:][>..]&, key: u8[:]) {
    if !contains(ids, key) { ids.push(gem_keep(page.bytes, key)); }
}

fn primary_stats(page: SkillPage&, book: game::Descriptions&, file: i64, links: game::Links&, rows: game::Stat[:][:], levels: GemLevels&) -> bool {
    if levels.visible == 0 { return true; }
    var groups = SkillGroups {};
    skill_groups(book, file, rows, groups);
    for id in groups.partial { page.note_stat(page.partial, id); }
    for id in groups.missing { page.note_stat(page.missing, id); }
    var fixed:    const u8[:][>..] = [];
    var changing: const u8[:][>..] = [];
    for group in groups.items {
        for id in group.ids {
            if group.changing { changing.push(id); }
            else { fixed.push(id); }
        }
    }
    let duration = "base_skill_effect_duration";
    let initial = skill_value(rows[0], duration);
    let common = all(rows) { row => skill_value(row, duration) == initial };
    if common && initial != 0 { page.progression.gem_property(page.bytes, 0, "duration", scaled_gem_number(initial, 1000)); }
    let first = rows[0];
    let last = rows[levels.visible - 1];
    var seen:   const u8[:][>..] = [];
    var inputs: game::Stat[>..]  = [];
    for group in groups.items {
        if group.changing {
            inputs.clear();
            var nonzero = false;
            for id in group.ids {
                let low = skill_value(first, id);
                let high = skill_value(last, id);
                if low != 0 || high != 0 { nonzero = true; }
                inputs.push(game::Stat { id, low, high });
            }
            if nonzero { gem_line(page.summary, gem_stat_line(book, group.entry, inputs, page.error, false, true)); }
            else {
                let msg = str(gem_value(page.fields, "name"), ": no minimum or maximum level value for \"", group.key, "\".");
                page.note_stat(page.warnings, msg);
            }
        } else {
            if !(any(group.ids) { contains(changing, it) }) { gem_line(page.summary, gem_stat_line(book, group.entry, rows[0], page.error)); }
            for id in group.ids {
                let v = skill_value(rows[0], id);
                if v == 0 || contains(seen, id) { continue; }
                seen.push(id);
                page.progression.rows.push(GemRow { "gem_stats", 0, seen.len, gem_keep(page.bytes, id), gem_keep(page.bytes, str(v)) });
            }
        }
    }
    for i in levels.visible {
        let row = rows[i];
        let n = levels.gem_level(i);
        if !common {
            let v = skill_value(row, duration);
            if v != 0 { page.progression.gem_property(page.bytes, n, "duration", scaled_gem_number(v, 1000)); }
        }
        seen.clear();
        var lines: u8[>..] = [];
        for group in groups.items {
            if !group.changing || !(any(group.ids) { skill_value(row, it) != 0 }) { continue; }
            gem_line(lines, gem_stat_line(book, group.entry, row, page.error));
            for id in group.ids {
                let v = skill_value(row, id);
                if v == 0 || contains(seen, id) || contains(fixed, id) { continue; }
                seen.push(id);
                page.progression.rows.push(GemRow { "gem_stats", n, seen.len, gem_keep(page.bytes, id), gem_keep(page.bytes, str(v)) });
            }
        }
        if lines.len > 0 {
            let text = links.keywords(lines, false, true);
            page.progression.rows.push(GemRow { "gem_level_text", n, 0, "text", gem_keep(page.bytes, text) });
        }
    }
    return page.error.len == 0;
}
