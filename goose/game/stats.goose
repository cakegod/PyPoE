namespace game;
import std;
import math;

fn stat_text(data: u8[:], descriptions: bool = false) -> u8[>..], bool {
    let bom = starts_with(data, "\xff\xfe");
    if !bom && !descriptions { return str(data), true; }
    var pos = if bom { 2 } else { 0 };
    return utf16(data, pos, false, false);
}

// A bound's magnitude is its specificity; a negative sign excludes the interval.
// Zero denotes a malformed bound and never matches.
struct StatBound { low: i64, high: i64, rank: i64 }

fn compile_bound(rule: u8[:]) -> StatBound {
    let negate = starts_with(rule, "!");
    let body = if negate { rule[1..] } else { rule };
    let low, high, range = split_once(body, '|');
    let a, has_a = parse_int(low);
    let b, has_b = parse_int(if range { high } else { low });
    // Arohongui's Embrace uses 1|99# for an open upper bound.
    if (!has_a && low != "#") || (range && !has_b && high != "#" && high != "99#") { return StatBound { 0, 0, 0 }; }
    let score = if has_a && has_b { 3 } else if has_a || has_b { 2 } else { 1 };
    return StatBound { if has_a { a } else { -9223372036854775808 }, if has_b { b } else { 9223372036854775807 }, if negate { -score } else { score } };
}

fn rating(bound: StatBound, value) -> i64 {
    if (bound.low <= value && value <= bound.high) { return bound.rank; }
    return -bound.rank;
}

fn accepts(rule: u8[:], value) -> bool { return compile_bound(rule).rating(value) > 0; }

struct StatNumber { value: f64, places: i64 = -1, fixed: bool = false }

fn scale_stat(n: StatNumber&, name: u8[:], per_point: bool = false) -> bool {
    var base = name;
    if ends_with(name, "_2dp_if_required") || ends_with(name, "_1dp_if_required") {
        n.places = name[name.len - "2dp_if_required".len] - '0';
        base = name[..name.len - "_2dp_if_required".len];
    } else if ends_with(name, "_0dp") || ends_with(name, "_1dp") || ends_with(name, "_2dp") {
        n.places = name[name.len - 3] - '0';
        n.fixed = true;
        base = name[..name.len - 4];
    }
    if base == "divide_by_two" { n.value /= 2; }
    else if base == "divide_by_three" { n.value /= 3; }
    else if base == "divide_by_four" { n.value /= 4; }
    else if base == "divide_by_five" || base == "old_leech_percent" { n.value /= 5; }
    else if base == "divide_by_six" { n.value /= 6; }
    else if base == "divide_by_ten" || base == "divide_by_twenty_then_double" || base == "deciseconds_to_seconds" || base == "locations_to_metres" { n.value /= 10; }
    else if base == "divide_by_twelve" { n.value /= 12; }
    else if base == "divide_by_fifteen" { n.value /= 15; }
    else if base == "divide_by_twenty" { n.value /= 20; }
    else if base == "divide_by_fifty" { n.value /= 50; }
    else if base == "divide_by_one_hundred" { n.value /= 100; }
    else if base == "divide_by_one_hundred_and_negate" { n.value /= -100; }
    else if base == "milliseconds_to_seconds_halved" || base == "old_leech_permyriad" { n.value /= 500; }
    else if base == "divide_by_ten_thousand" { n.value /= 10000; n.fixed = false; }
    else if base == "permyriad_per_minute_to_%_per_second" { n.value /= 6000; n.places = 1; }
    else if base == "multiplicative_damage_modifier" { n.value += 100; }
    else if base == "multiplicative_permyriad_damage_modifier" { n.value = n.value / 100 + 100; }
    else if base == "30%_of_value" { n.value = n.value * 30 / 100; }
    else if base == "60%_of_value" { n.value = n.value * 60 / 100; }
    else if base == "multiply_by_four" || base == "multiply_by_four_and_" { n.value *= 4; }
    else if base == "double" { n.value *= 2; }
    else if base == "negate_and_double" { n.value *= -2; }
    else if base == "times_twenty" { n.value *= 20; }
    else if base == "times_one_point_five" { n.value *= 1.5; }
    else if base == "multiply_by_ten" { n.value *= 10; }
    else if base == "multiply_by_one_hundred" { n.value *= 100; }
    else if base == "plus_two_hundred" { n.value += 200; }
    else if base == "invert_chance" { n.value = 100 - n.value; }
    else if base == "add_one" { n.value += 1; }
    else if base == "subtract_one" { n.value -= 1; }
    else if base == "degrees_per_second_to_degrees" || base == "one_hundred_divide_by_value" {
        if n.value == 0 { return false; }
        n.value = (if base == "degrees_per_second_to_degrees" { 360.0 } else { 100.0 }) / n.value;
        n.places = 2;
    }
    else if base == "milliseconds_to_seconds" || base == "per_minute_to_per_second" {
        let seconds = base == "milliseconds_to_seconds";
        if !seconds && n.places < 0 { n.places = 1; }
        let divisor: f64 = if seconds { 1000.0 } else { 60.0 };
        // Scale before division to keep decimal ties exact for integral client values.
        if n.places > 0 && (!per_point || n.fixed) {
            let scale: f64 = if n.places == 1 { 10.0 } else { 100.0 };
            n.value = round(n.value * scale / divisor) / scale;
        } else { n.value /= divisor; }
    } else { return false; }
    if n.places == 0 { n.value = trunc(n.value); }
    return true;
}

// A gem stores the increment per 1% in permille. Only the marked
// operands scale to 20% quality. Duration and cap companions stay intact.
fn quality_slot(mask: u64, index: i64) -> bool {
    return index < 64 && (mask & ((1 as u64) << index)) != 0;
}

fn quantify(modifiers: u8[:], values, numbers: StatNumber[>..]&, quality_mask: u64 = 0, per_point: i64[:] = []) -> bool {
    for value, i in values {
        var n = StatNumber { value, -1, false };
        if quality_slot(quality_mask, i) { n.value = if per_point.len > 0 { per_point[i] / 1000.0 } else { n.value / 50 }; }
        numbers.push(n);
    }
    let rules = words(modifiers);
    var j = 0;
    while j < rules.len {
        let name = rules[j]; j++;
        if name == "custom_hidden" || name == "canonical_line" || name == "markup" { continue; }
        if j == rules.len { return false; }
        let arg = rules[j]; j++;
        if name == "reminderstring" || name == "custom_veiled" || name == "custom_client_string" { continue; }
        let pos, ok = parse_int(arg);
        if !ok || pos < 1 || pos > numbers.len { return false; }
        let i = pos - 1;
        if name == "canonical_stat" || name == "weapon_tree_unique_base_type_name" || name == "pelagic_pearl_slot" { continue; }
        if name == "negate" { numbers[i].value = -numbers[i].value; }
        else if name == "divide_by_one_thousand" { numbers[i].value /= 1000; }
        else if !scale_stat(numbers[i], name, per_point.len > 0 && quality_slot(quality_mask, i)) { return false; }
    }
    return true;
}
fn stat_number(out: u8[>..]&, n: StatNumber, input: f64) {
    let value = if input == 0 { 0.0 } else { input };
    if n.places > 0 || floor(value) != value {
        var precision = n.places;
        if precision < 0 {
            precision = 5;
            var scaled = abs(value);
            while scaled >= 10 && precision > 0 { scaled /= 10; precision--; }
            while scaled < 1 && precision < 16 { scaled *= 10; precision++; }
        }
        format_flt(out, value, precision);
        if !n.fixed && precision > 0 {
            while out[out.len - 1] == '0' { out.pop(); }
            if out[out.len - 1] == '.' { out.pop(); }
        }
    } else { format(out, value as i64); }
}
struct StatLabel { slot: i64, text: const u8[:] }
fn render_stat(template: u8[:], modifiers: u8[:], values: i64[:], upper: i64[:] = [], standalone: bool = false, missing: u64 = 0, progression: bool = false, labels: StatLabel[:] = [], quality_mask: u64 = 0, standard_quality: bool = false) -> u8[>..], bool {
    return render_numeric_stat(template, modifiers, values, upper, standalone, missing, progression, labels, quality_mask, standard_quality);
}

fn render_numeric_stat(template: u8[:], modifiers: u8[:], values, upper: i64[:], standalone: bool, missing: u64, progression: bool, labels: StatLabel[:], quality_mask: u64, standard_quality: bool, bounded: bool = false) -> u8[>..], bool {
    var numbers: StatNumber[>..] = [];
    var ends:    StatNumber[>..] = [];
    if upper.len != 0 && upper.len != values.len { return str(""), false; }
    if !quantify(modifiers, values, numbers, if standard_quality { quality_mask } else { 0 }, upper) { return str(""), false; }
    if upper.len != 0 && !quantify(modifiers, upper, ends, quality_mask) { return str(""), false; }
    if bounded {
        for number in numbers { if !finite_stat_amount(number.value) { return str(""), false; } }
        for number in ends { if !finite_stat_amount(number.value) { return str(""), false; } }
    }
    var rolls = 0;
    for x, i in upper { if x != values[i] { rolls++; } }
    var out: u8[>..] = [];
    var next = 0;
    var at = 0;
    while at < template.len {
        let c = template[at]; at++;
        if c == '%' && at < template.len && template[at] == '%' { at++; out.push('%'); continue; }
        if c == '\\' && at < template.len && template[at] == 'n' { at++; out.push('\n'); continue; }
        if c != '{' { out.push(c); continue; }
        var end = at;
        while end < template.len && template[end] != '{' && template[end] != '}' { end++; }
        if end == template.len || template[end] != '}' { out.push(c); continue; }
        var pos = at;
        while pos < end && template[pos] >= '0' && template[pos] <= '9' { pos++; }
        let spec = template[pos..end];
        if spec.len > 0 && spec[0] != ':' && !(any(["d", "%", "+", "-", "+d", "-d", "+%", "-%"]) { it == spec }) { out.push(c); continue; }
        var slot = next;
        if pos > at {
            let index, ok = parse_int(template[at..pos]);
            if !ok { return str(""), false; }
            slot = index;
        }
        if slot < 0 || slot >= numbers.len { return str(""), false; }
        if standalone && slot < 64 && (missing & ((1 as u64) << slot)) != 0 { return str(""), true; }
        next = slot + 1; at = end + 1;
        var replaced = false;
        for label in labels { if label.slot == slot { out.append(label.text); replaced = true; break; } }
        if replaced { continue; }
        var n = numbers[slot];
        var last = if ends.len > 0 { ends[slot].value } else { n.value };
        if !progression && rolls == 1 && (standalone || (values[slot] < 0 && upper[slot] <= 0)) && n.value > last && last >= 0 {
            let tmp = n.value; n.value = last; last = tmp;
        }
        if contains(spec, '+') && last > 0 { out.push('+'); }
        if ends.len == 0 || upper[slot] == values[slot] { stat_number(out, n, last); }
        else {
            if last < 0 { out.push('-'); }
            out.push('(');
            // Wiki per-point quality can be smaller than the client display step (0.02 m).
            var start = n;
            if standard_quality && quality_slot(quality_mask, slot) && !start.fixed && start.places >= 0 { start.places = 5; }
            stat_number(out, start, if last < 0 { -n.value } else { n.value });
            out.push('-');
            stat_number(out, n, if last < 0 { -last } else { last });
            out.push(')');
        }
    }
    return out, true;
}

fn translate(text: u8[:], ids: u8[:], values: i64[:], language: u8[:], upper: i64[:] = []) -> u8[>..], bool {
    var book = Descriptions {};
    let names = words(ids);
    if names.len != values.len || (upper.len != 0 && upper.len != values.len) || !book.index_text("", text, language) { return str(""), false; }
    var stats: Stat[>..] = [];
    for id, i in names { stats.push(Stat { id, values[i], if upper.len == 0 { values[i] } else { upper[i] } }); }
    for group in book.groups {
        if group.ids.len != names.len { continue; }
        var same = true;
        for id, i in names { if group.ids[i] != id { same = false; break; } }
        if !same { continue; }
        var low: i64[>..] = []; var high: i64[>..] = [];
        let rule, missing = select_rule(group, stats, false, low, high);
        if rule.bounds.len > 0 { return render_stat(rule.template, rule.modifiers, low, high); }
    }
    return str(""), false;
}
