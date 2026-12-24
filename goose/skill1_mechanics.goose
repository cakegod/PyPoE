import std;
import math;

// Keep the legacy dictionary insertion order, including the two adjacent crit
// columns: a nonzero attack crit replaces spell crit in the same wiki slot.
struct Skill1Column { source: const u8[:], target: const u8[:], mode: i64 = 0, divisor: i64 = 1, bonus: i64 = 0, stats: bool = false }
// mode 0: omit zero; 1: retain zero; 2/3: ordered amount/type list;
// 4: derived nonzero duration in milliseconds, not a physical DAT column.
let skill1_columns = [
    Skill1Column { "CostAmounts", "cost_amounts", 2 }, Skill1Column { "CostTypes", "cost_types", 3 },
    Skill1Column { "CostMultiplier", "cost_multiplier", 1 }, Skill1Column { "StoredUses", "stored_uses" },
    Skill1Column { "Cooldown", "cooldown", 0, 1000 }, Skill1Column { "VaalSouls", "vaal_souls_requirement" },
    Skill1Column { "VaalStoredUses", "vaal_stored_uses" }, Skill1Column { "SoulGainPreventionDuration", "vaal_soul_gain_prevention_time", 0, 1000 },
    Skill1Column { "SpellCritChance", "critical_strike_chance", 0, 100, 0, true }, Skill1Column { "AttackCritChance", "critical_strike_chance", 0, 100, 0, true },
    Skill1Column { "DamageEffectiveness", "damage_effectiveness", 1, 100, 100, true }, Skill1Column { "BaseMultiplier", "damage_multiplier", 1, 100, 100, true },
    Skill1Column { "AttackSpeedMultiplier", "attack_speed_multiplier", 1, 1, 100 }, Skill1Column { "BaseDuration", "duration", 4, 1000 },
    Skill1Column { "ManaReservationFlat", "mana_reservation_flat" }, Skill1Column { "ManaReservationPercent", "mana_reservation_percent", 0, 100 },
    Skill1Column { "LifeReservationFlat", "life_reservation_flat" }, Skill1Column { "LifeReservationPercent", "life_reservation_percent", 0, 100 },
    Skill1Column { "AttackTime", "attack_time", 0, 1000 }];
struct Skill1Text { start: i32 = 0, stop: i32 = 0 }
root struct Skill1Mechanics { bytes: u8[>..] = [], values: Skill1Text[>..] = [], levels: i64 = 0 }
fn skill1_n(value: f64) -> u8[>..] {
    var magnitude = abs(value); var exponent = 0; var mantissa = value;
    if magnitude >= 999999.5 || (magnitude > 0 && magnitude < 0.00009999995) {
        while magnitude >= 10 { magnitude /= 10; mantissa /= 10; exponent++; }
        while magnitude < 1 && magnitude > 0 { magnitude *= 10; mantissa *= 10; exponent--; }
        if magnitude >= 9.999995 { mantissa = if value < 0 { -1.0 } else { 1.0 }; exponent++; }
        var result = str(""); game::stat_number(result, game::StatNumber { mantissa }, mantissa);
        format(result, if exponent < 0 { "e-" } else { "e+" }); if abs(exponent) < 10 { result.push('0'); } format(result, abs(exponent)); return result;
    }
    var out = str(""); game::stat_number(out, game::StatNumber { value }, value); return out;
}
fn skill1_same_cost(a: game::Cells&, b: game::Cells&) -> bool {
    if a.count != b.count { return false; }
    for i in a.count { if a.missing(i) != b.missing(i) || (!a.missing(i) && a.integer(i) != b.integer(i)) { return false; } }
    return true;
}
fn skill1_prepare_mechanics(m: Skill1Mechanics&, axis: Skill1Level[:], effects: game::Table&, stats: game::Table&, costs: game::Table&, duration_ms: f64[:], err: u8[>..]&) -> bool {
    if axis.len == 0 || (duration_ms.len != 0 && duration_ms.len != axis.len) { err.append("Invalid PoE 1 mechanical level axis."); return false; }
    m.values.clear(); m.bytes.clear(); m.levels = axis.len; m.values.resize((axis.len + 1) * skill1_columns.len, Skill1Text {});
    let costid = costs.column("Id");
    for spec, c in skill1_columns {
        let t = if spec.stats { stats } else { effects };
        let col = t.column(spec.source);
        if spec.mode != 4 && col.size <= 0 { format(err, "Missing PoE 1 mechanical column: ", spec.source); return false; }
        var values: game::Cells[>..] = []; var common = true;
        for lv, i in axis {
            if spec.mode == 4 { if duration_ms.len > 0 && duration_ms[i] != duration_ms[0] { common = false; } continue; }
            let raw, ok = t.values(if spec.stats { lv.stats } else { lv.effect }, col);
            if !ok { format(err, "Invalid ", spec.source, " at level ", lv.number); return false; }
            if i > 0 && !skill1_same_cost(values[0], raw) { common = false; }
            values.push(raw);
        }
        for i in (if common { 1 } else { axis.len }) {
            var text = str(""); let step = if common { 0 } else { i + 1 };
            if spec.mode == 4 {
                if duration_ms.len == 0 || duration_ms[i] == 0 { continue; }
                text.append(skill1_n(duration_ms[i] / 1000.0));
            } else {
                let v = values[i];
                if spec.mode == 2 || spec.mode == 3 {
                    if v.count == 0 || (!common && v.missing(0)) { continue; }
                    for j in v.count {
                        if j > 0 { text.push(','); }
                        if spec.mode == 2 { if v.missing(j) { text.append("None"); } else { format(text, v.integer(j)); } }
                        else {
                            let row = v.integer(j);
                            if v.missing(j) || row < 0 || row >= costs.count { format(err, "Invalid cost type at level ", axis[i].number); return false; }
                            let id, ok = costs.text(row, costid); if !ok { err.append("Invalid CostTypes Id."); return false; } text.append(id);
                        }
                    }
                } else {
                    if v.missing(0) { continue; } let n = v.integer(0);
                    if spec.mode == 0 && n == 0 { continue; }
                    if spec.divisor == 1 { format(text, n + spec.bonus); }
                    else { text.append(skill1_n((n as f64) / spec.divisor + spec.bonus)); }
                }
            }
            let slot = if c > 0 && spec.target == skill1_columns[c - 1].target { c - 1 } else { c };
            let start = m.bytes.len; m.bytes.append(text);
            m.values[step * skill1_columns.len + slot] = Skill1Text { start as i32, m.bytes.len as i32 };
        }
    }
    return true;
}
fn skill1_mechanical_fields<Put>(m: Skill1Mechanics&, support: bool, step: i64) {
    if step < 0 || step > m.levels { return; }
    let prefix = if step == 0 { str("static_") } else { str("level", step, "_") };
    for spec, c in skill1_columns {
        let v = m.values[step * skill1_columns.len + c];
        if v.stop > v.start && (support || spec.source != "CostMultiplier") { Put(str(prefix, spec.target), m.bytes[v.start..v.stop]); }
    }
}
