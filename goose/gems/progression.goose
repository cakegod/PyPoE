// The same sparse rows serve compact Item output and validation of imported drafts.
import std;
import math;

struct GemRow {
    table: const u8[:],
    group: i64,
    slot:  i64,
    key:   const u8[:],
    value: const u8[:],
}
struct GemProgression {
    count: i64         = 0,
    fixed: i64         = 0,
    rows:  GemRow[>..] = [],
}

fn gem_index(text: u8[:]) -> i64 {
    if text.len == 0 || text.len > 3 || text[0] == '0' { return -1; }
    var n = 0;
    for c in text { if !gem_is_digit(c) { return -1; } n = n * 10 + c - '0'; }
    return n;
}

fn gem_identifier(s: u8[:], stat: bool) -> bool {
    if s.len == 0 { return false; }
    for c in s {
        if gem_is_digit(c) || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_' { continue; }
        if stat && contains(".+%-", c) { continue; }
        return false;
    }
    return true;
}

fn gem_number(text: u8[:], decimal: bool = false) -> bool {
    let n, ok = parse_flt(trim(text));
    return ok && is_finite(n) && (decimal || floor(n) == n);
}

fn gem_mechanical(field: u8[:], value: u8[:], common: bool) -> bool {
    if field == "cost_types" || field == "cost_amounts" {
        for token in split(value, ',') {
            if field == "cost_types" {
                if !common || !gem_identifier(trim_start(token), false) { return false; }
            } else if !gem_number(token) { return false; }
        }
        return true;
    }
    for name in ["cost_multiplier", "attack_time", "critical_strike_chance", "damage_effectiveness", "cooldown", "vaal_soul_gain_prevention_time", "damage_multiplier", "duration"] {
        if name == field { return gem_number(value, true); }
    }
    for name in ["level_requirement", "dexterity_requirement", "strength_requirement", "intelligence_requirement", "stored_uses", "vaal_souls_requirement", "vaal_stored_uses", "attack_speed_multiplier", "mana_reservation_flat", "mana_reservation_percent", "life_reservation_flat", "life_reservation_percent", "spirit_reservation_flat", "experience"] {
        if name == field { return gem_number(value); }
    }
    return false;
}

fn gem_header(table: u8[:]) -> const u8[:] {
    if table == "gem_static" { return "field; value"; }
    if table == "gem_levels" { return "level; field; value"; }
    if table == "gem_stats" { return "level; slot; value; stat_id"; }
    if table == "gem_quality_stats" { return "quality_type; slot; value; stat_id"; }
    if table == "gem_level_text" { return "level; text"; }
    return "";
}

fn grouped_stats(raw: u8[:], p: GemProgression&) -> bool {
    var name: const u8[:] = raw[..0];
    var populated = false;
    var lines = 0;
    for line in split(raw, '\n') {
        if trim(line).len == 0 { continue; }
        lines++;
        let cells = gem_cells(line, false);
        if lines == 1 { if trim(line) != "stat_id" { return false; } continue; }
        if lines == 2 {
            if cells.len != 3 || cells[0] != "level" || cells[1] != "slot" || cells[2] != "value" { return false; }
        } else if cells.len == 1 && gem_identifier(cells[0], true) {
            if name.len > 0 && !populated { return false; }
            name = cells[0]; populated = false;
        } else {
            if cells.len != 3 || name.len == 0 { return false; }
            let group = if cells[0] == "static" { 0 } else { gem_index(cells[0]) };
            let slot = gem_index(cells[1]);
            if group < 0 || slot < 1 || !gem_number(cells[2]) { return false; }
            p.rows.push(GemRow { "gem_stats", group, slot, name, cells[2] });
            populated = true;
        }
    }
    return populated;
}

fn gem_value(fields: GemField[:], key: u8[:]) -> const u8[:] {
    for f in fields { if f.key == key { return f.value; } }
    return "";
}

fn gem_row_less(a: GemRow, b: GemRow) -> bool {
    if a.table != b.table {
        for key in ["gem_static", "gem_levels", "gem_stats", "gem_quality_stats", "gem_level_text"] {
            if key == a.table { return true; }
            if key == b.table { return false; }
        }
    }
    if a.group != b.group { return a.group < b.group; }
    if a.slot != b.slot { return a.slot < b.slot; }
    if a.key == b.key { return false; }
    for name in ["level_requirement", "strength_requirement", "dexterity_requirement", "intelligence_requirement", "cost_types", "cost_amounts"] {
        if a.key == name { return true; }
        if b.key == name { return false; }
    }
    return compare(a.key, b.key) < 0;
}

fn gem_check_rows(p: GemProgression&, quality: bool[:]) -> const u8[:] {
    sort(p.rows) { a, b => gem_row_less(a, b) };
    var start = 0;
    for r, i in p.rows {
        if i > 0 && (r.table != p.rows[i - 1].table || r.group != p.rows[i - 1].group) { start = i; }
        if !gem_table_field(r.table) { return "gem_format"; }
        if r.table != "gem_quality_stats" && r.table != "gem_stats" && r.slot != 0 { return r.table; }
        if r.table == "gem_static" && r.group != 0 { return r.table; }
        if r.table == "gem_quality_stats" {
            if r.group < 1 || r.group >= quality.len { return r.table; }
            quality[r.group] = true;
        } else if r.group == 0 && (r.table == "gem_static" || r.table == "gem_stats") {
            // Static values have no level.
        } else if r.group < 1 || (if p.fixed > 0 { r.group != p.fixed } else { r.group > p.count }) { return r.table; }
        if r.table == "gem_stats" || r.table == "gem_quality_stats" {
            if r.slot != i - start + 1 || r.slot > 999 || !gem_identifier(r.key, true) || !gem_number(r.value) { return r.table; }
        } else if r.table == "gem_level_text" {
            if trim(r.value).len == 0 || contains(r.value, '\n') || contains(r.value, '\r') { return r.table; }
        } else if !gem_mechanical(r.key, r.value, r.table == "gem_static") { return r.table; }
        for j in start..i { if p.rows[j].key == r.key { return r.table; } }
    }
    for i in 2..quality.len { if quality[i] && !quality[i - 1] { return "gem_quality_stats"; } }
    return "";
}

fn gem_flat_header(table: u8[:], line: u8[:]) -> bool {
    let labels = split(gem_header(table), "; ");
    let cells = gem_cells(line, table == "gem_level_text");
    if cells.len != labels.len { return false; }
    for cell, i in cells { if cell != labels[i] { return false; } }
    return true;
}

fn read_gem_rows(f: GemField, p: GemProgression&) -> bool {
    let table = f.key;
    var lines = 0;
    for line in split(f.value, '\n') {
        if trim(line).len == 0 { continue; }
        lines++;
        if lines == 1 { if !gem_flat_header(table, line) { return false; } continue; }
        let cells = gem_cells(line, table == "gem_level_text");
        if (any(cells) { it.len == 0 }) { return false; }
        if table == "gem_static" {
            if cells.len != 2 { return false; }
            p.rows.push(GemRow { table, 0, 0, cells[0], cells[1] });
            continue;
        }
        let group = if table == "gem_stats" && cells[0] == "static" { 0 } else { gem_index(cells[0]) };
        if table == "gem_levels" {
            if cells.len != 3 { return false; }
            p.rows.push(GemRow { table, group, 0, cells[1], cells[2] });
        } else if table == "gem_level_text" {
            if cells.len != 2 { return false; }
            p.rows.push(GemRow { table, group, 0, "text", cells[1] });
        } else {
            if cells.len != 4 { return false; }
            p.rows.push(GemRow { table, group, gem_index(cells[1]), cells[3], cells[2] });
        }
    }
    return lines > 1;
}

// Validation errors identify the source argument. Discard the partial result on failure.
fn decode_gem(fields: GemField[:], p: GemProgression&) -> const u8[:] {
    let version = gem_value(fields, "gem_format");
    var quality: bool[1000] = [false; 1000];
    for f in fields {
        if f.key == "gem_level_count" { p.count = gem_index(f.value); }
        if f.key == "gem_fixed_level" { p.fixed = gem_index(f.value); }
    }
    if version != "1" && version != "3" {
        if p.count != 0 || p.fixed != 0 || (version.len > 0 && version != "2") { return "gem_format"; }
        return "";
    }
    if version == "1" && p.count == 0 && p.fixed == 0 {
        for table in ["gem_levels", "gem_stats", "gem_quality_stats"] {
            let raw = trim_start(gem_value(fields, table));
            if raw.len == 0 { continue; }
            let line, rest, more = split_once(raw, '\n');
            if !gem_flat_header(table, line) { return ""; }
            break;
        }
    }
    if p.count < 0 || p.count > 200 { return "gem_level_count"; }
    if p.fixed != 0 && (p.fixed < 1 || p.fixed > 200 || p.count != 1 || any(fields) { it.key == "gem_min_level" }) { return "gem_fixed_level"; }
    for f in fields {
        let k = f.key;
        if gem_table_field(k) {
            if !read_gem_rows(f, p) { return k; }
        } else if starts_with(k, "quality_type") {
            let n, tail, found = split_once(k["quality_type".len..], '_');
            if found && tail == "stat_text" {
                let index = gem_index(n);
                if index < 1 { return k; }
                quality[index] = true;
            } else if found && starts_with(tail, "stat") && tail.len > 4 && gem_is_digit(tail[4]) { return k; }
        } else if (starts_with(k, "level") && k.len > 5 && gem_is_digit(k[5])) || (starts_with(k, "static_") && k != "static_stat_text") { return k; }
    }
    return gem_check_rows(p, quality);
}

fn pack_gem(p: GemProgression&, fields: GemField[>..]&, store: u8[>..]&) -> const u8[:] {
    if p.count < 0 || p.count > 200 { return "gem_level_count"; }
    var quality: bool[1000] = [false; 1000];
    for f in fields {
        if f.key == "gem_level_count" || f.key == "gem_format" || gem_table_field(f.key) { return f.key; }
        if starts_with(f.key, "quality_type") && ends_with(f.key, "_stat_text") {
            let n = gem_index(f.key["quality_type".len..f.key.len - "_stat_text".len]);
            if n < 1 { return f.key; }
            quality[n] = true;
        }
    }
    if p.fixed != 0 && (p.fixed < 1 || p.fixed > 200 || p.count != 1 || gem_value(fields, "gem_min_level").len > 0) { return "gem_fixed_level"; }
    let error = gem_check_rows(p, quality);
    if error.len > 0 { return error; }
    fields.push(GemField { "gem_format", "1" });
    if p.count > 0 { gem_field_add(fields, store, "gem_level_count", str(p.count)); }
    if p.fixed > 0 { gem_field_add(fields, store, "gem_fixed_level", str(p.fixed)); }
    var i = 0;
    while i < p.rows.len {
        let table = p.rows[i].table;
        let start = store.len;
        format(store, "\n", gem_header(table));
        while i < p.rows.len && p.rows[i].table == table {
            let r = p.rows[i];
            store.push('\n');
            if table != "gem_static" {
                if r.group == 0 { store.append("static; "); }
                else { format(store, r.group, "; "); }
            }
            if table == "gem_level_text" { store.append(r.value); }
            else if r.slot > 0 { format(store, r.slot, "; ", r.value, "; ", r.key); }
            else { format(store, r.key, "; ", r.value); }
            i++;
        }
        fields.push(GemField { table, store[start..] });
    }
    return "";
}
