import std;

// Expand only unsigned, parenthesised ranges. Preserve signs and surrounding
// wording so two effects with the same numbers don't count as a match.
fn range_end(line: u8[:], high: bool) -> u8[>..] {
    var out = str("");
    for part, i in split(line, '(') {
        if i == 0 { out.append(part); continue; }
        let pair, rest, closed = split_once(part, ')');
        let a, b, found = split_once(pair, '-');
        if closed && found && gem_number(a, true) && gem_number(b, true) {
            out.append(if high { b } else { a }); out.append(rest);
        } else { out.push('('); out.append(part); }
    }
    return out;
}

// A zero-duration quality description is suspect only when the same
// ordinary effect and a unique level duration agree on nonzero seconds.
fn duration_issue(fields: GemField[:], quality: u8[:], summary: u8[:]) -> const u8[:] {
    if find(quality, " over 0 seconds") < 0 { return ""; }
    var id = -1; var seconds = 0;
    for f, idx in fields {
        if !starts_with(f.key, "level1_stat") || !ends_with(f.key, "_id") || !ends_with(f.value, "_duration_ms") { continue; }
        if id >= 0 { return ""; }
        let ms, ok = parse_int(gem_value(fields, str(f.key[..f.key.len - 3], "_value")));
        if !ok || ms <= 0 || ms % 1000 != 0 { return ""; }
        id = idx; seconds = ms / 1000;
    }
    if id < 0 { return ""; }
    for line in split(quality, "<br>") {
        let prefix, tail, found = split_once(line, " over 0 seconds"); if !found { continue; }
        for other in split(summary, "<br>") {
            let start, end, present = split_once(other, str(" over ", seconds, " seconds"));
            if present && end == tail && text_delta(prefix, start) == "Numbers" { return fields[id].value; }
        }
    }
    return "";
}

fn actor_time(via: u8[:], seconds: u8[:]) -> const u8[:] {
    let label, values, start = split_once(via, "primary cast ");
    let first, rest, mid = split_once(values, " ms; commanded effect ");
    if !start || label.len != 0 || !mid || !ends_with(rest, " ms") { return "Unknown"; }
    let a, valid = parse_int(first); let b, ok = parse_int(rest[..rest.len - 3]);
    let value, number = parse_flt(seconds);
    if !valid || !ok || !number { return "Unknown"; }
    if value == (a as f64) / 1000 { return if a == b { "Both" } else { "Primary" }; }
    return if value == (b as f64) / 1000 { "Commanded effect" } else { "Neither" };
}

// Require a same-level wiki operand exactly halfway between each pair of
// printed numbers. Similar-looking decimal differences alone aren't enough.
fn half_step(fields: GemField[:], field: u8[:], before: u8[:], after: u8[:]) -> bool {
    let level, tail, found = split_once(field, "_stat_text");
    if !found || tail.len > 0 || !starts_with(level, "level") { return false; }
    let prefix = str(level, "_stat");
    fn supported(a: u8[:], b: u8[:]) -> bool {
        for f in fields {
            if !starts_with(f.key, prefix) || !ends_with(f.key, "_id") { continue; }
            let ms = f.value == "base_active_skill_buff_stack_gain_frequency_ms" || f.value == "blood_boil_application_interval_ms";
            if !ms && find(f.value, "_per_minute") < 0 { continue; }
            let n, ok = parse_int(gem_value(fields, str(f.key[..f.key.len - 3], "_value")));
            let unit = if ms { 10 } else { 6 };
            if !ok || n <= 0 || n > 2147483647 || n % unit != unit / 2 { continue; }
            let scale = if ms { 100 } else { 10 };
            if scaled_gem_number(n / unit, scale) == a && scaled_gem_number(n / unit + 1, scale) == b { return true; }
        }
        return false;
    }
    fn next(text: u8[:], pos: i64) -> i64 {
        var j = pos; while j < text.len && digit(text[j]) { j++; }
        if j + 1 < text.len && text[j] == '.' && digit(text[j + 1]) { j++; while j < text.len && digit(text[j]) { j++; } }
        return j;
    }
    var i = 0; var j = 0; var changed = false;
    while i < before.len && j < after.len {
        if digit(before[i]) && digit(after[j]) {
            let x = next(before, i); let y = next(after, j);
            if before[i..x] != after[j..y] {
                if !supported(before[i..x], after[j..y]) { return false; }
                changed = true;
            }
            i = x; j = y;
        } else if before[i] == after[j] { i++; j++; } else { return false; }
    }
    return changed && i == before.len && j == after.len;
}

// Only compare a range against a unique same-wording level line. Never
// compare different lines by position, especially for multi-effect gems.
fn range_match(line: u8[:], levels: u8[:], high: bool) -> const u8[:] {
    let end = range_end(line, high); if end == line { return ""; }
    var result = 0;
    for candidate in split(levels, "<br>") {
        if candidate != end && text_delta(candidate, end) != "Numbers" { continue; }
        if result != 0 { return "Ambiguous"; }
        result = if candidate == end { 1 } else { 2 };
    }
    return if result == 1 { "Match" } else if result == 2 { "Mismatch" } else { "" };
}

fn tier_explains(before: u8[:], after: u8[:], first: u8[:], tier: u8[:]) -> bool {
    if before == after || range_end(before, true) != range_end(after, true) { return false; }
    var count = 0;
    for line in split(before, "<br>") {
        if line.len == 0 { continue; }
        if find(str("<br>", after, "<br>"), str("<br>", line, "<br>")) >= 0 { continue; }
        if range_match(line, first, false) != "Match" { return false; }
        var matched = false;
        for current in split(after, "<br>") {
            if range_end(current, true) == range_end(line, true) && range_match(current, tier, false) == "Match" {
                if matched { return false; }
                matched = true;
            }
        }
        if !matched { return false; }
        count++;
    }
    return count > 0;
}

fn primary_summary(text: u8[:]) -> const u8[:] {
    let first, rest, more = split_once(text, "<br><br>");
    let section, next, other = split_once(first, "<br><big>");
    return section;
}

// Only a single, direct percentage stat: transformed units and multi-stat
// descriptions require a translation rule rather than a permille guess.
fn quality_percent(fields: GemField[:], quality: u8[:]) -> const u8[:] {
    let id = gem_value(fields, "quality_type1_stat1_id");
    if !(ends_with(id, "_+%") || ends_with(id, "_%") || ends_with(id, "_+%_final")) || gem_value(fields, "quality_type1_stat2_id").len > 0 { return ""; }
    let value, ok = parse_int(gem_value(fields, "quality_type1_stat1_value"));
    if !ok || value <= 0 || value > 1000000 { return ""; }
    let prefix, numbers, found = split_once(quality, '(');
    let pair, tail, percent = split_once(numbers, ")%");
    let low, high, range = split_once(pair, '-');
    if !found || !percent || !range || !gem_number(low, true) || !gem_number(high, true) || contains(tail, '(') || find(quality, "<br>") >= 0 { return ""; }
    if (low == "0" || low == scaled_gem_number(value, 1000)) && high == scaled_gem_number(value, 50) { return "Match"; }
    return "Review scaling";
}

fn queue_priority(hold: u8[:], kind: u8[:], actor: bool) -> const u8[:] {
    if hold.len > 0 { return ""; }
    if actor { return "Actor"; }
    if kind == "Prior client" { return "Patch"; }
    if kind == "Number" { return "Review"; }
    return "";
}

struct VisibleEffect { section: const u8[:], text: const u8[:], used: bool = false }

// Consume each occurrence once, preferring exact matches in the same section.
// A different sentence is not evidence that the underlying stat was removed.
fn effect_changes<Emit>(wiki: u8[:], client: u8[:]) {
    fn collect(text: u8[:], out: VisibleEffect[>..]&) {
        var section: const u8[:] = text[..0];
        for part in split(text, "<br>") {
            let line = trim(part); if line.len == 0 { continue; }
            if starts_with(line, "<big>") && ends_with(line, "</big>") { section = line; continue; }
            out.push(VisibleEffect { section, line });
        }
    }
    var a: VisibleEffect[>..] = []; var b: VisibleEffect[>..] = [];
    collect(wiki, a); collect(client, b);
    for pass in 3 {
        for left, i in a {
            if left.used { continue; }
            for right, j in b {
                if right.used || (pass != 2 && left.section != right.section) { continue; }
                if pass == 1 {
                    let delta = text_delta(left.text, right.text);
                    if delta != "Numbers" && delta != "Zero lower bound" { continue; }
                } else if left.text != right.text { continue; }
                a[i].used = true; b[j].used = true;
                if pass != 0 { Emit(if pass == 1 { "Different operands" } else { "Section changed" }, left.text, right.text, left.section, right.section); }
                break;
            }
        }
    }
    for left in a { if !left.used { Emit("Wiki only", left.text, "", left.section, ""); } }
    for right in b { if !right.used { Emit("Client only", "", right.text, "", right.section); } }
}
