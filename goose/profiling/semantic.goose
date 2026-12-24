namespace profiling;
import std;

// A deliberately separate integer oracle for single-operand client lines.
// Don't guess at unsupported transforms, compound operands or custom labels.
fn decimal(out: u8[>..]&, value: i64, divisor: i64, precision: i64, fixed: bool) {
    let scale = [1, 10, 100, 1000, 10000, 100000][precision];
    let rounded = (abs(value) * scale + (if precision == 0 { 0 } else { divisor / 2 })) / divisor;
    if value < 0 && rounded > 0 { out.push('-'); }
    format(out, rounded / scale);
    if precision == 0 || (!fixed && rounded % scale == 0) { return; }
    out.push('.');
    var unit = scale;
    while unit > 1 {
        unit /= 10; format(out, rounded / unit % 10);
        if !fixed && rounded % unit == 0 { break; }
    }
}

fn oracle(out: u8[>..]&, template: u8[:], modifiers: u8[:], low: i64, high: i64, quality: bool, standard: bool = false) -> bool {
    if low < -10000000000 || high < -10000000000 || low > 10000000000 || high > 10000000000 { return false; }
    var a = low; var b = high;
    var den = if quality { 50 } else { 1 };
    if standard { a = high; b = high * 20; den = 1000; }
    var digits = 5; var fixed = false;
    let parts = words(modifiers);
    if parts.len > 0 {
        if parts.len != 2 || parts[1] != "1" { return false; }
        var name = parts[0];
        if ends_with(name, "_if_required") { name = name[..name.len - "_if_required".len]; }
        else { fixed = ends_with(name, "dp"); }
        if ends_with(name, "dp") && name.len > 4 {
            digits = name[name.len - 3] - '0';
            if digits < 0 || digits > 2 { return false; }
            name = name[..name.len - 4];
        }
        if name == "negate" { a = -a; b = -b; }
        else if name == "milliseconds_to_seconds" || name == "divide_by_one_thousand" { den *= 1000; }
        else if name == "per_minute_to_per_second" { den *= 60; if digits == 5 { digits = 1; } }
        else if name == "locations_to_metres" || name == "divide_by_ten" || name == "deciseconds_to_seconds" { den *= 10; }
        else if name == "divide_by_one_hundred" { den *= 100; }
        else if name == "divide_by_one_hundred_and_negate" { den *= 100; a = -a; b = -b; }
        else if name == "multiplicative_damage_modifier" { a += 100 * den; b += 100 * den; }
        else if name == "invert_chance" { a = 100 * den - a; b = 100 * den - b; }
        else { return false; }
    }
    let before, rest, slot = split_once(template, '{');
    let spec, after, end = split_once(rest, '}');
    if !slot || !end || contains(after, '{') || contains(template, '\\') { return false; }
    if !contains(["", "0", "0:d", "0:+d", "0:+", ":+d", "0:+%", "0:%"], spec) { return false; }
    format_replaced(out, before, "%%", "%");
    if contains(spec, '+') && b > 0 { out.push('+'); }
    if a == b { decimal(out, a, den, digits, fixed); }
    else {
        if b < 0 { out.push('-'); a = -a; b = -b; }
        out.push('('); decimal(out, a, den, if standard && !fixed { 5 } else { digits }, fixed); out.push('-'); decimal(out, b, den, digits, fixed); out.push(')');
    }
    format_replaced(out, after, "%%", "%");
    return true;
}

fn damage_range(out: u8[>..]&, template: u8[:], low: i64[:], high: i64[:]) -> bool {
    if low.len != 2 || high.len != 2 { return false; }
    let before, after, found = split_once(template, "{0} to {1}");
    if !found || contains(before, '{') || contains(after, '{') || contains(template, '\\') { return false; }
    var range: u8[>..] = [];
    if !oracle(range, "{0} to ", "", low[0], high[0], false) || !oracle(range, "{0}", "", low[1], high[1], false) { return false; }
    format(out, before, range, after);
    return true;
}

fn spectre_diff(out: u8[>..]&, label: u8[:], before: u8[:], after: u8[:]) {
    if before != after { format(out, label, ": ", before, " -> ", after, "; "); }
}

fn spectre_skills(before: u8[:], after: u8[:]) -> const u8[:] {
    if before == after { return "Same"; }
    if before.len != after.len { return "Changed"; }
    for id in split(before, ',') {
        var balance = 0;
        for entry in split(before, ',') { if entry == id { balance++; } }
        for entry in split(after, ',') { if entry == id { balance--; } }
        if balance != 0 { return "Changed"; }
    }
    return "Order only";
}
