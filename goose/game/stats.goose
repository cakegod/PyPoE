namespace game;
import std;
import math;

fn stat_text(data: u8[:], descriptions: bool = false) -> u8[>..], bool {
    let bom = starts_with(data, "\xff\xfe");
    if !bom && !descriptions { return str(data), true; }
    var pos = if bom { 2 } else { 0 };
    return utf16(data, pos, false, false);
}

fn accepts(rule: u8[:], value: i64) -> bool {
    let negated = starts_with(rule, "!");
    let body = if negated { rule[1..] } else { rule };
    if body == "#" { return !negated; }
    let low, high, range = split_once(body, '|');
    let a, valid = parse_int(low);
    if !range { return valid && ((value == a) != negated); }
    let b, ok = parse_int(high);
    if (!valid && low != "#") || (!ok && high != "#") { return false; }
    return ((low == "#" || value >= a) && (high == "#" || value <= b)) != negated;
}

struct StatNumber { value: f64, places: i64 = -1, fixed: bool = false }

fn scale_stat(n: StatNumber&, name: u8[:]) -> bool {
    var base = name;
    if ends_with(name, "_2dp_if_required") {
        n.places = 2;
        base = name[..name.len - "_2dp_if_required".len];
    } else if ends_with(name, "_0dp") || ends_with(name, "_1dp") || ends_with(name, "_2dp") {
        n.places = name[name.len - 3] - '0';
        n.fixed = true;
        base = name[..name.len - 4];
    }
    if base == "divide_by_two" { n.value /= 2; }
    else if base == "divide_by_one_hundred" { n.value /= 100; }
    else if base == "milliseconds_to_seconds" || base == "per_minute_to_per_second" {
        let seconds = base == "milliseconds_to_seconds";
        if !seconds && n.places < 0 { n.places = 1; }
        let divisor: f64 = if seconds { 1000.0 } else { 60.0 };
        // Scale before division to keep decimal ties exact for integral client values.
        if n.places > 0 {
            let scale: f64 = if n.places == 1 { 10.0 } else { 100.0 };
            n.value = round(n.value * scale / divisor) / scale;
        } else { n.value /= divisor; }
    } else { return false; }
    if n.places == 0 { n.value = trunc(n.value); }
    return true;
}

fn quantify(modifiers: u8[:], values: i64[:], numbers: StatNumber[>..]&) -> bool {
    for value in values { numbers.push(StatNumber { value, -1, false }); }
    let rules = words(modifiers);
    var j = 0;
    while j < rules.len {
        let name = rules[j]; j++;
        if name == "custom_hidden" { continue; }
        if j == rules.len { return false; }
        let arg = rules[j]; j++;
        if name == "reminderstring" || name == "custom_veiled" || name == "custom_client_string" { continue; }
        let pos, ok = parse_int(arg);
        if !ok || pos < 1 || pos > numbers.len { return false; }
        let i = pos - 1;
        if name == "negate" { numbers[i].value = -numbers[i].value; }
        else if name == "divide_by_ten" { numbers[i].value /= 10; }
        else if name == "divide_by_one_thousand" { numbers[i].value /= 1000; }
        else if !scale_stat(numbers[i], name) { return false; }
    }
    return true;
}
fn stat_number(out: u8[>..]&, n: StatNumber, value: f64) {
    if n.places > 0 {
        format_flt(out, value, n.places);
        if !n.fixed {
            while out[out.len - 1] == '0' { out.pop(); }
            if out[out.len - 1] == '.' { out.pop(); }
        }
    } else if floor(value) == value { format(out, value as i64); }
    else { format(out, value); }
}
fn render_stat(template: u8[:], modifiers: u8[:], values: i64[:], upper: i64[:] = [], standalone: bool = false, missing: u64 = 0, progression: bool = false) -> u8[>..], bool {
    var numbers: StatNumber[>..] = [];
    var ends:    StatNumber[>..] = [];
    if !quantify(modifiers, values, numbers) { return str(""), false; }
    if upper.len != 0 && (upper.len != values.len || !quantify(modifiers, upper, ends)) { return str(""), false; }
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
        var n = numbers[slot];
        var last = if ends.len > 0 { ends[slot].value } else { n.value };
        if !progression && rolls == 1 && (standalone || (values[slot] < 0 && upper[slot] <= 0)) && n.value > last && last >= 0 {
            let tmp = n.value; n.value = last; last = tmp;
        }
        if contains(spec, '+') && last > 0 { out.push('+'); }
        if last == n.value { stat_number(out, n, last); }
        else {
            if last < 0 { out.push('-'); }
            out.push('(');
            stat_number(out, n, if last < 0 { -n.value } else { n.value });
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
