namespace game;
import std;
import math;

fn stat_text(data: u8[:]) -> u8[>..], bool {
    if !starts_with(data, "\xff\xfe") { return str(data), true; }
    if data.len % 2 != 0 { return str(""), false; }
    var terminated: u8[>..] = [];
    terminated.append(data);
    terminated.push(0); terminated.push(0);
    var pos = 2;
    let decoded, ok = utf16(terminated, pos, false);
    return decoded, ok && pos == terminated.len;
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
    if rules.len % 2 != 0 { return false; }
    for j in rules.len / 2 {
        let name = rules[2 * j];
        if name == "reminderstring" { continue; }
        let pos, ok = parse_int(rules[2 * j + 1]);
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
fn render_stat(template: u8[:], modifiers: u8[:], values: i64[:], upper: i64[:] = []) -> u8[>..], bool {
    var numbers: StatNumber[>..] = [];
    var ends:    StatNumber[>..] = [];
    if !quantify(modifiers, values, numbers) { return str(""), false; }
    if upper.len != 0 && (upper.len != values.len || !quantify(modifiers, upper, ends)) { return str(""), false; }
    var out: u8[>..] = [];
    var next = 0;
    var rest: const u8[:] = template;
    loop {
        let before, after, more = split_once(rest, '{');
        out.append(before);
        if !more { break; }
        let field, remaining, closed = split_once(after, '}');
        if !closed { return str(""), false; }
        let index, spec, colon = split_once(field, ':');
        var slot = next;
        if index.len == 0 { next++; }
        else {
            let n, ok = parse_int(index);
            if !ok { return str(""), false; }
            slot = n;
        }
        if slot < 0 || slot >= numbers.len { return str(""), false; }
        let n = numbers[slot];
        let last = if ends.len > 0 { ends[slot].value } else { n.value };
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
        rest = remaining;
    }
    return out, true;
}

// Match one ordered group, preserving the file's variant precedence. A missing
// locale falls back to English; unknown quantifiers must not invent a value.
fn translate(text: u8[:], ids: u8[:], values: i64[:], language: u8[:], upper: i64[:] = []) -> u8[>..], bool {
    var header = false;
    var active = false;
    var locale: const u8[:] = text[..0];
    var left = 0;
    var fallback: u8[>..] = [];
    var best = -1; var matched = false;
    for raw in split(text, '\n') {
        let line = trim(raw);
        if line.len == 0 { continue; }
        if line == "description" { if active { break; } header = true; active = false; left = 0; locale = text[..0]; continue; }
        if header {
            header = false;
            let keys = words(line);
            let names = words(ids);
            if keys.len != names.len + 1 || names.len != values.len { continue; }
            let count, ok = parse_int(keys[0]);
            active = ok && count == values.len;
            for id, i in names { if keys[i + 1] != id { active = false; } }
            continue;
        }
        if !active { continue; }
        if starts_with(line, "lang \"") && ends_with(line, "\"") && line.len >= 7 { locale = line[6..line.len - 1]; left = 0; continue; }
        if left == 0 {
            let n, ok = parse_int(line);
            if !ok || n < 0 { return str(""), false; }
            left = n;
            continue;
        }
        left--;
        let requested = locale == language || (locale.len == 0 && language == "English");
        if !requested && locale.len != 0 { continue; }
        let bounds, rest, quote = split_once(line, '"');
        let template, modifiers, closed = split_once(rest, '"');
        let rules = words(bounds);
        if !quote || !closed || rules.len != values.len { return str(""), false; }
        var score = if requested { 4 * values.len } else { 0 };
        for rule, i in rules {
            if !accepts(rule, values[i]) { score = -1; break; }
            score += if rule == "#" { 1 } else if contains(rule, '#') { 2 } else { 3 };
        }
        if score <= best { continue; }
        best = score;
        let rendered, ok = render_stat(template, modifiers, values, upper);
        matched = ok; fallback.clear();
        if ok { fallback.append(rendered); }
    }
    return fallback, matched;
}
