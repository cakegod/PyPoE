namespace profiling;
import std;

fn evidence_header() -> const u8[:] { return "article\trevision\tdraft\thold\tline\tkind\tvalue\tdetail\tquote\n"; }

// Only a single literal target, never a link label or an inferred tier.
fn named_support(text: u8[:]) -> const u8[:] {
    var target: const u8[:] = text;
    if (starts_with(text, "{{il|") || starts_with(text, "{{sl|")) && ends_with(text, "}}") {
        let title, alias, ok = split_once(text[5..text.len - 2], '|'); target = trim(title);
    } else if starts_with(text, "[[") && ends_with(text, "]]") {
        let title, alias, ok = split_once(text[2..text.len - 2], '|'); target = trim(title);
    }
    for ch in target { if contains("[]{}|<>.,:;#=\t", ch) { return ""; } }
    return target;
}
fn seconds_ms(text: u8[:]) -> i64 {
    let whole, fraction, point = split_once(text, '.');
    if whole.len == 0 || whole.len > 6 || (point && fraction.len == 0) || fraction.len > 3 { return -1; }
    var value = 0;
    for part in [whole, fraction] {
        for c in part { if c < '0' || c > '9' { return -1; } value = value * 10 + (c - '0'); }
    }
    for i in 3 - fraction.len { value *= 10; }
    return value;
}
// Start after the parsed Item. Ignore examples, comments, other templates and
// historical assertions. Preserve the observed line, including wiki markup.
fn editor_statements(body: u8[:], offset: i64, title: u8[:], revision: i64, draft: u8[:], hold: u8[:], name: u8[:], patch: u8[:], out: u8[>..]&) {
    let prefix = str(title, "\t", revision, "\t", draft, "\t", hold, "\t");
    let linked = str("[[", title, "]]");
    let no_damage = str(linked, " deals no damage. It also cannot apply [[exposure]], as it does not [[hit]].");
    let no_hit = str(title, " does not [[hit]].");
    let triggered = str("The triggered ", title, " skill has a default ");
    var version = str(""); var lead = true; var history = false; var recommended = false;
    var skip = str(""); var depth = 0;
    for raw, i in split(body, '\n') {
        let line = trim(raw); if line.len == 0 { continue; }
        if skip.len > 0 { if contains(line, '<') { let lower = str(line); to_lower(lower); if find(lower, skip) >= 0 { skip.clear(); } } continue; }
        if contains(line, '<') {
            let lower = str(line); to_lower(lower);
            for tag in ["<!--", "<nowiki", "<pre", "<code", "<ref", "<math", "<syntaxhighlight", "<source", "<gallery"] {
                let start = find(lower, tag); if start < 0 { continue; }
                let close = if tag == "<!--" { str("-->") } else { str("</", tag[1..], ">") };
                if find(lower[start..], close) < 0 && (tag == "<!--" || find(lower[start..], "/>") < 0) { skip.append(close); break; }
            }
            continue;
        }
        if contains(line, '\t') || contains(line, '\r') { continue; }
        if depth > 0 || starts_with(line, "{{") {
            if depth == 0 && line == "{{Recommended support gems" && !history { recommended = true; }
            if depth == 0 && starts_with(line, "{{Version history table row|") {
                let v, rest, ok = split_once(line["{{Version history table row|".len..], '|');
                if ok && v.len > 0 && (patch == v || starts_with(patch, str(v, "."))) { version = str(v); }
                history = true;
            }
            let inside = recommended && depth == 2 && starts_with(line, "|t");
            for ch in line { if ch == '{' { depth++; } if ch == '}' { depth--; } }
            if depth <= 0 { recommended = false; depth = 0; }
            if !inside || depth != 2 { continue; }
        }
        if starts_with(line, "==") {
            lead = false;
            let section = visible_quality(line);
            if find(section, "history") >= 0 || find(section, "patch notes") >= 0 || find(section, "references") >= 0 { history = true; }
            continue;
        }
        if history { continue; }
        fn emit(kind: u8[:], value: u8[:], detail: u8[:] = "") {
            if value.len > 0 { format(out, prefix, offset + i + 1, "\t", kind, "\t", value, "\t", detail, "\t", line, "\n"); }
        }
        if recommended && starts_with(line, "|t") {
            let slot, link, ok = split_once(line[1..], '='); let key = trim(slot);
            if ok && key.len == 4 && key[1] >= '1' && key[1] <= '5' && key[2] == '_' && key[3] >= '1' && key[3] <= '9' {
                emit("Recommended", named_support(trim(link)), key);
            }
            continue;
        }
        if lead && starts_with(line, "'''") {
            let subject, rest, ok = split_once(line[3..], "''' is ");
            if ok && subject.len > 0 && named_support(subject) == subject {
                emit("Lead", subject, name); lead = false;
                let sentence, more, end = split_once(rest, '.');
                for weapon in ["Bow", "Crossbow", "Spear", "Wand", "Dagger", "Flail", "Talisman"] {
                    let lower = str(weapon); to_lower(lower);
                    if end && ends_with(sentence, str(" requires a [[", lower, "]]")) { emit("Weapon", weapon); }
                }
            }
        }
        // A behaviour statement is not a negative skill-type assertion.
        if find(line, no_damage) >= 0 || line == no_hit {
            emit("Behaviour", "Hit", "does not hit");
        }
        fn duration(phrase: u8[:], role: u8[:]) {
            let seconds, tail, ok = split_once(phrase, " seconds.");
            if ok { let ms = seconds_ms(seconds); if ms >= 0 { emit("Cooldown", str(ms), role); } }
        }
        if starts_with(line, triggered) {
            let prefix_text, seconds, ok = split_once(line, "a default [[cooldown]] of ");
            if ok { duration(seconds, "additional effect"); }
        }
        let command = "This skill grants a [[Command]] skill, \"";
        if starts_with(line, command) {
            let command_name, desc, ok = split_once(line[command.len..], "\", ");
            if ok && named_support(command_name) == command_name {
                emit("Command", command_name);
                let desc_first, seconds, valid = split_once(desc, ". It has a cooldown of ");
                if valid && find(desc_first, ". ") < 0 { duration(seconds, "minion command"); }
            }
        }
        let text = if starts_with(line, "* ") { line[2..] } else { line };
        for who in ["This skill", "The skill", title, linked[..]] {
            if !starts_with(text, who) { continue; }
            let first, tail, stopped = split_once(text, ". ");
            let statement = if stopped && !ends_with(first, "(e.g") { first } else if ends_with(text, ".") { text[..text.len - 1] } else { text[..0] };
            if statement.len < who.len { continue; }
            let rest = statement[who.len..];
            for verb, j in [" can be supported by ", " cannot be supported by "] {
                if starts_with(rest, verb) { emit(if j == 0 { "Can support" } else { "Cannot support" }, named_support(rest[verb.len..])); }
            }
            for verb in [" is not compatible with effects which consume ", " is not compatible with effects that consume "] {
                if starts_with(rest, verb) && ends_with(rest, ")") {
                    let reason, example, ok = split_once(rest[..rest.len - 1], " (e.g. ");
                    if ok { emit("Cannot support", named_support(example), reason); }
                }
            }
            if starts_with(rest, " has a ") && rest.len > 23 && ends_with(rest, " second cooldown") {
                let ms = seconds_ms(rest[7..rest.len - " second cooldown".len]);
                if ms >= 0 { emit("Cooldown", str(ms)); }
            }
            if starts_with(rest, " deals ") {
                let pct, level, ok = split_once(rest[7..], "% of Attack Damage at gem level ");
                if ok && note_number(pct) >= 0 && note_number(level) > 0 { emit("Damage", pct, level); }
            }
            if rest.len > 0 && rest[0] == ' ' { break; }
        }
    }
    format(out, prefix, "0\tRevision\t", name, "\t", version, "\t\n");
}
