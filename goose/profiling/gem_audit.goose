namespace profiling;
import game from "../game";
import std;
import math;

// Evaluate in tenths, independently of the exporter's floating-point offset.
fn attribute_need(level: i64, percent: i64) -> i64 {
    if level < 0 || percent < 0 || level > 2147483647 || percent > 2147483647 { return -1; }
    let rounded = floor((17 * level - 1) * pow(percent / 100.0, 0.9) / 10 + 0.5) as i64;
    return if rounded < 4 { 0 } else { rounded + 4 };
}

// -1 = primary quality, 0 = static, positive = actual level, not ordinal.
fn gem_slots(f: DraftFields&, out: LevelProperty[>..]&) -> bool {
    for key, i in ["gem_stats", "gem_quality_stats"] {
        let table = f.values.get(key); guard table else { continue; }
        for line, j in split(table, '\n') {
            if j == 0 { continue; }
            let parts = split(line, ';'); if parts.len != 4 { return false; }
            let raw = trim(parts[0]);
            let n, valid = parse_int(raw);
            if raw != "static" && (!valid || n < 1) { return false; }
            out.push(LevelProperty { if i == 1 { -1 } else if raw == "static" { 0 } else { n }, trim(parts[3]), trim(parts[2]) });
        }
    }
    for name in f.names {
        if !ends_with(name, "_id") { continue; }
        let prefix, slot, ok = split_once(name, "_stat"); if !ok { continue; }
        var level = 0;
        if prefix == "quality_type1" { level = -1; }
        else if starts_with(prefix, "level") {
            let raw = f.values.get(prefix); guard raw else { return false; }
            let n, valid = parse_int(raw); if !valid || n <= 0 { return false; }
            level = n;
        } else if prefix != "static" { continue; }
        let stat = f.values.get(name); let amount = f.values.get(str(name[..name.len - 2], "value"));
        if !stat { return false; }
        if !amount { continue; }
        out.push(LevelProperty { level, stat, amount });
    }
    return true;
}

fn slot_result(slots: LevelProperty[:], level: i64, key: u8[:], value: i64) -> const u8[:] {
    var found = false;
    for item in slots {
        if item.key != key || (level != item.level && !(item.level == 0 && level > 0)) { continue; }
        if found { return "duplicate"; }
        if !matches_number(item.value, value, 1) { return "wrong"; }
        found = true;
    }
    return if found { "matched" } else { "missing" };
}

struct StatSum { ref: i64, amount: i64 }
struct GemCoverage { primary: i64 = 0, quality: i64 = 0, gaps: i64 = 0, vectors: i64 = 0 }

// Zip before skipping null IDs. Implicit flags count once; numeric contributions add.
fn add_vector(c: GemCoverage&, out: StatSum[>..]&, t: game::Table&, row: i64, ids: u8[:], values: u8[:], id: u8[:]) {
    let keys, ok = t.list(row, t.column(ids)); if !ok { abort(ids); }
    let flags = values.len == 0;
    let amounts, valid = t.list(row, t.column(if flags { ids } else { values })); if !valid { abort(values); }
    var incomplete = keys.count != amounts.count;
    for i in min(keys.count, amounts.count) {
        if keys.missing(i) || amounts.missing(i) { incomplete = true; continue; }
        let ref = keys.integer(i); let n = if flags { 1 } else { amounts.integer(i) };
        var found = false;
        for &x in out {
            if x.ref != ref { continue; }
            if !flags { x.amount += n; }
            found = true; break;
        }
        if !found { out.push(StatSum { ref, n }); }
    }
    if incomplete { c.vectors++; print("gem_vector_gap\t", id, "\t", row, "\t", ids, "\t", keys.count, "\t", amounts.count); }
}

fn verify_sums(c: GemCoverage&, sums: StatSum[:], names: const u8[:][:], slots: LevelProperty[:], id: u8[:], level: i64) -> i64 {
    var duration = 0;
    for x in sums {
        if x.amount == 0 { continue; }
        if x.ref < 0 || x.ref >= names.len { abort(id); }
        let key = names[x.ref];
        if key == "base_skill_effect_duration" { duration = x.amount; }
        let result = slot_result(slots, level, key, x.amount);
        if result != "matched" {
            c.gaps++; print("gem_stat_gap\t", id, "\t", level, "\t", key, "\t", x.amount, "\t", result);
        } else if level == -1 { c.quality++; } else { c.primary++; }
    }
    return duration;
}
