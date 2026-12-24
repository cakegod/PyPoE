namespace game;
import std;

// Native exporter rules, shared with source-bound review. The ratio rounds
// half up at two decimals; it is not Python's binary float ties-to-even.
fn weapon_attack_speed(speed: i64) -> i64 { return if speed > 0 { (100000 + speed / 2) / speed } else { -1 }; }
fn append_equipment_number(out: u8[>..]&, value: i64, scale: i64 = 1) {
    if value < 0 { out.push('-'); } let n = abs(value); format(out, n / scale);
    if n % scale != 0 { out.push('.'); } var place = scale;
    while n % place != 0 { place /= 10; out.push(('0' + n / place % 10) as u8); }
}
struct WeaponNumeric { field: const u8[:], column: const u8[:], scale: i64 }
const weapon_numeric = [WeaponNumeric { "physical_damage_min", "DamageMin", 1 }, WeaponNumeric { "physical_damage_max", "DamageMax", 1 }, WeaponNumeric { "attack_speed", "Speed", 100 }];
fn weapon_numeric_value(t: Table&, row: i64, field: i64) -> i64 {
    let c = t.cells(row, t.column(weapon_numeric[field].column)); if c.missing(0) { return -1; }
    let value = c.integer(0); return if field == 2 { weapon_attack_speed(value) } else { value };
}
