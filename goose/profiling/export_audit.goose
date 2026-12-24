namespace profiling;
import game from "../game";
import std;

// Compare decimal text in source units, without rounding away discrepancies.
// DAT int values and our largest scale (1000) fit comfortably in i64.
fn matches_number(text: u8[:], expected: i64, scale: i64) -> bool {
    let negative = starts_with(text, "-");
    let digits = text[if negative { 1 } else { 0 }..];
    if digits.len == 0 || digits[0] == '.' || digits[digits.len - 1] == '.' { return false; }
    var factor = scale; var value = 0; var fraction = false;
    for c in digits {
        if c == '.' && !fraction { fraction = true; continue; }
        if c < '0' || c > '9' || value > 4294967296 { return false; }
        if fraction && factor == 1 { if c != '0' { return false; } continue; }
        if fraction { factor /= 10; }
        value = value * 10 + (c - '0');
    }
    return (if negative { -value } else { value }) * factor == expected;
}

fn matches_cell(text: u8[:], table: game::Table&, row: i64, column: game::Column, element: i64, scale: i64) -> bool {
    let cells, ok = table.values(row, column);
    if !ok || cells.missing(element) { return false; }
    let n = cells.integer(element);
    if scale == -1 {
        // Milliseconds per attack → attacks/sec, rounded to hundredths.
        return n > 0 && matches_number(text, (200000 / n + 1) / 2, 100);
    }
    return matches_number(text, n, scale);
}

// Slots after the direct Stats list are owned by buff templates, not by
// spare StatNValue columns on the passive. Return -1 for an unresolved slot.
fn buff_slot(passives: game::Table&, buffs: game::Table&, row: i64, slot: i64) -> i64, i64 {
    let direct, ok = passives.list(row, passives.column("Stats"));
    let refs, valid = passives.list(row, passives.column("PassiveSkillBuffs"));
    if !ok || !valid || slot < direct.count { return -1, 0; }
    var remaining = slot - direct.count;
    for i in refs.count {
        let owner = refs.integer(i);
        let values, found = buffs.list(owner, buffs.column("Buff_StatValues"));
        if !found { return -1, 0; }
        if remaining < values.count { return owner, remaining; }
        remaining -= values.count;
    }
    return -1, 0;
}

fn level_numbers(text: u8[:], cells: game::Cells&, scale: i64, bonus: i64) -> bool {
    let values = split(text, ',');
    if cells.count != values.len || cells.count == 0 { return false; }
    for v, i in values {
        if cells.missing(i) || !matches_number(trim(v), cells.integer(i) + bonus, scale) { return false; }
    }
    return true;
}
