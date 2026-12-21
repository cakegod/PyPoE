namespace game;
import std;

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
    if rule == "#" { return true; }
    if starts_with(rule, "!") {
        let n, valid = parse_int(rule[1..]);
        return valid && n != value;
    }
    let low, high, range = split_once(rule, '|');
    let a, valid = parse_int(low);
    if !range { return valid && value == a; }
    let b, ok = parse_int(high);
    return (low == "#" || (valid && value >= a)) && (high == "#" || (ok && value <= b));
}

fn render_stat(template: u8[:], modifiers: u8[:], values: i64[:]) -> u8[>..], bool {
    var numbers: f64[>..] = [];
    for value in values { numbers.push(value); }
    let rules = words(modifiers);
    if rules.len % 2 != 0 { return str(""), false; }
    for j in rules.len / 2 {
        let name = rules[2 * j];
        if name == "reminderstring" { continue; }
        let pos, ok = parse_int(rules[2 * j + 1]);
        if !ok || pos < 1 || pos > numbers.len { return str(""), false; }
        let i = pos - 1;
        if name == "negate" { numbers[i] = -numbers[i]; }
        else if name == "divide_by_one_hundred" { numbers[i] /= 100; }
        else if name == "divide_by_ten" { numbers[i] /= 10; }
        else if name == "divide_by_one_thousand" { numbers[i] /= 1000; }
        else { return str(""), false; }
    }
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
        let value = numbers[slot];
        if spec == "+d" && value >= 0 { out.push('+'); }
        if floor(value) == value { format(out, value as i64); }
        else { format(out, value); }
        rest = remaining;
    }
    return out, true;
}

// Match one ordered group, preserving the file's variant precedence. A missing
// locale falls back to English; unknown quantifiers must not invent a value.
fn translate(text: u8[:], ids: u8[:], values: i64[:], language: u8[:]) -> u8[>..], bool {
    var header = false;
    var active = false;
    var locale: const u8[:] = text[..0];
    var left = 0;
    var fallback: u8[>..] = [];
    for raw in split(text, '\n') {
        let line = trim(raw);
        if line.len == 0 { continue; }
        if line == "description" { header = true; active = false; left = 0; locale = text[..0]; continue; }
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
        if !requested && (locale.len != 0 || fallback.len > 0) { continue; }
        let bounds, rest, quote = split_once(line, '"');
        let template, modifiers, closed = split_once(rest, '"');
        let rules = words(bounds);
        if !quote || !closed || rules.len != values.len { return str(""), false; }
        var valid = true;
        for rule, i in rules { if !accepts(rule, values[i]) { valid = false; break; } }
        if !valid { continue; }
        let rendered, ok = render_stat(template, modifiers, values);
        if requested { return rendered, ok; }
        if ok { fallback.append(rendered); }
    }
    return fallback, fallback.len > 0;
}
