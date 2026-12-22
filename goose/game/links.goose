namespace game;
import std;
import dictionary;

struct LinkRule { spelling: const u8[:], title: const u8[:], context: const u8[:], next: i64 }
root struct Links {
    terms:     dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    overrides: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    bytes:     u8[>..]                              = [],
    heads:     dictionary<i64, i64>                 = dictionary<i64, i64> {},
    rules:     LinkRule[>..]                        = [],
    passes:    i64                                  = 0,
}

fn keep(l: Links&, s: u8[:]) -> const u8[:] {
    let at = l.bytes.len;
    l.bytes.append(s);
    return l.bytes[at..];
}

fn keyword_terms(l: Links&, table: Table&) {
    let key = table.column("Id"); let term = table.column("Term");
    for i in table.count {
        let id, ok = table.text(i, key);
        let text, valid = table.text(i, term);
        if ok && valid && !l.terms.contains(id) { l.terms.insert(l.keep(id), l.keep(text)); }
    }
}

fn prefix_key(pass: i64, word: u8[:]) -> i64 {
    return pass * 65536 + (word[0] as i64) * 256 + word[1];
}

fn init_links(l: Links&, first: bool) {
    if !first {
        for row in split(embed_file("data/keywords.tsv"), '\n') {
            let id, values, ok = split_once(row, '\t');
            if ok { l.overrides.insert(id, values); }
        }
        return;
    }
    // Reverse insertion gives each spelling the same priority as its declaration.
    let rows = split(embed_file("data/links.tsv"), '\n');
    for j in rows.len {
        let row = rows[rows.len - 1 - j];
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        let pass, valid = parse_int(fields[0]);
        if !valid || fields.len < 4 { abort("invalid link dictionary"); }
        l.passes = max(l.passes, pass + 1);
        let kind = fields[2];
        for i in fields.len - 3 {
            var word = str(fields[fields.len - 1 - i]); to_lower(word);
            let key = if word == "*" { pass * 65536 } else { prefix_key(pass, if kind == "support" { "le" } else { word[..] }) };
            let old = l.heads.get(key);
            var next = -1;
            if old { next = old; }
            l.heads.insert(key, l.rules.len);
            l.rules.push(LinkRule { l.keep(word), fields[1], kind, next });
        }
    }
}

fn suffix(display: u8[:], prefix: u8[:]) -> bool {
    if !starts_with(display, prefix) { return false; }
    let rest = display[prefix.len..];
    return !contains(rest, 39) && !contains(rest, ' ');
}

fn target(l: Links&, id: u8[:], display: u8[:]) -> const u8[:] {
    let values = l.overrides.get(id);
    if values {
        let initial, options, found = split_once(values, '\t');
        if initial == "-" { return ""; }
        if initial.len > 0 && initial == display { return initial; }
        var best = initial;
        var length = -1;
        if found {
            for pair in split(options, '\t') {
                let name, page, separate = split_once(pair, '|');
                if name.len > length && suffix(display, name) {
                    best = if separate { page } else { name };
                    length = name.len;
                }
            }
        }
        if best.len > 0 { return best; }
    }
    let term = l.terms.get(id);
    if term { return term; }
    return id;
}

fn keywords(l: Links&, text: u8[:], first: bool, strip: bool = false) -> u8[>..] {
    if !strip && (find(text, "[DNT") >= 0 || find(text, "[UNUSED") >= 0) { return str(text); }
    var out: u8[>..] = [];
    var i = 0;
    while i < text.len {
        let c = text[i]; i++;
        if !first && !strip && c == '\r' { continue; }
        if !first && !strip && c == '\n' { out.append("<br>"); continue; }
        if c != '[' || (i > 1 && text[i - 2] == '[') { out.push(c); continue; }
        let token, end, closed = split_once(text[i..], ']');
        if !closed || token.len == 0 || contains(token, '[') || starts_with(end, "]") { out.push(c); continue; }
        i += token.len + 1;
        let id, label, both = split_once(token, '|');
        let display = if both { label } else { id };
        if strip { out.append(display); }
        else if first { format(out, "{{keyword|", if id == display { id } else { token }, "}}"); }
        else {
            let name = l.target(id, display);
            if name.len == 0 { out.append(display); }
            else if (!both && !contains(name, '(')) || (both && id == display) { format(out, "[[", display, "]]"); }
            else if both && suffix(display, name) { format(out, "[[", name, "]]", display[name.len..]); }
            else { format(out, "[[", name, "|", display, "]]"); }
        }
    }
    return out;
}

fn letter(c: u8) -> bool { c >= 'a' && c <= 'z' }
fn word_byte(c: u8) -> bool { letter(c) || c == '_' || (c >= '0' && c <= '9') || c >= 128 }

fn extent(rule: LinkRule, before: u8[:], tail: u8[:]) -> i64 {
    let mode = rule.context;
    var start = 0;
    if mode == "support" {
        if !starts_with(tail, "level ") { return 0; }
        start = 6;
        while start < tail.len && tail[start] >= '0' && tail[start] <= '9' { start++; }
        if start == 6 || start == tail.len || tail[start] != ' ' { return 0; }
        start++;
    }
    if !starts_with(tail[start..], rule.spelling) { return 0; }
    let n = start + rule.spelling.len;
    let after = tail[n..];
    if after.len > 0 && word_byte(after[0]) { return 0; }
    if mode.len == 0 { return n; }
    if mode == "support" && starts_with(after, " ") { return 0; }
    if mode == "guardian" && starts_with(after, "'s weapon") { return 0; }
    if mode == "flask" && (ends_with(before, "are ") || ends_with(before, "ain ") || ends_with(before, " to ") || starts_with(after, " duration")) { return 0; }
    if mode == "charge" && ends_with(before, " to ") { return 0; }
    if mode == "ring" && (ends_with(before, "small ") || ends_with(before, "edium ") || ends_with(before, "large ") || ends_with(before, "ssive ")) { return 0; }
    if mode == "ambush" && ends_with(before, "ng in ") { return 0; }
    if mode == "passive" && !ends_with(before, "ll is ") { return 0; }
    if mode == "linked" && !starts_with(after, " targ") && !starts_with(after, " play") { return 0; }
    if mode == "return" && !starts_with(after, " to you") { return 0; }
    if mode == "returning" && !starts_with(after, " projec") { return 0; }
    if mode == "blight" && !(any([" ches", " mons", " towe", " boss", " enem"]) { starts_with(after, it) }) { return 0; }
    return n;
}

struct SpanLink { start: i64, end: i64, rule: i64 }
fn english(l: Links&, text: u8[:]) -> u8[>..] {
    if l.passes == 0 || text.len < 2 { return str(text); }
    var lower = str(text); to_lower(lower);
    var words_at: SpanLink[>..] = [];
    var i = 0;
    while i + 1 < lower.len {
        if lower[i] == '[' && lower[i + 1] == '[' {
            let end = find(lower[i..], "]]");
            if end >= 0 { i += end + 2; continue; }
        }
        if (i == 0 || !word_byte(lower[i - 1])) && letter(lower[i]) { words_at.push(SpanLink { i, 0, -1 }); }
        i++;
    }
    for pass in l.passes {
        var end = 0;
        for w, j in words_at {
            if w.start < end { continue; }
            if w.end > 0 { end = w.end; continue; }
            let tail = lower[w.start..]; let before = lower[..w.start];
            let hit = l.heads.get(prefix_key(pass, tail));
            var pos = -1;
            if hit { pos = hit; }
            var n = 0;
            while pos >= 0 {
                let r = l.rules[pos];
                n = extent(r, before, tail);
                if n > 0 && r.context == "blight" && j + 1 < words_at.len && words_at[j + 1].start == w.start + n + 1 && words_at[j + 1].end > 0 { n = 0; }
                if n > 0 { break; }
                pos = r.next;
            }
            if n == 0 && pass == 0 && (ends_with(before, "allocates ") || (ends_with(before, "ll is ") && !starts_with(tail, "a jewel"))) {
                let line, rest, more = split_once(tail, '\n');
                n = line.len;
                while n > 0 && !word_byte(line[n - 1]) { n--; }
            }
            if n == 0 { continue; }
            for next in words_at[j + 1..] {
                if next.start >= w.start + n { break; }
                if next.end > 0 { n = 0; break; }
            }
            if n == 0 { continue; }
            end = w.start + n;
            words_at[j] = SpanLink { w.start, end, pos };
        }
    }
    var out: u8[>..] = [];
    var at = 0;
    for w in words_at {
        if w.end == 0 { continue; }
        out.append(text[at..w.start]);
        let display = text[w.start..w.end];
        let title = if w.rule < 0 { display } else { l.rules[w.rule].title };
        format(out, "[[", title);
        if display != title { format(out, "|", display); }
        out.append("]]"); at = w.end;
    }
    out.append(text[at..]);
    return out;
}

// Only pipes outside a balanced link or template separate Item arguments.
fn wiki_argument(out: u8[>..]&, value: u8[:]) {
    if !contains(value, '|') { out.append(value); return; }
    var closers: u8[>..<] = [];
    var i = 0;
    var start = 0;
    while i < value.len {
        let c = value[i];
        if i + 1 < value.len && c == value[i + 1] {
            if c == '[' || c == '{' {
                if closers.len == 0 { format_replaced(out, value[start..i], "|", "{{!}}"); start = i; }
                closers.push(if c == '[' { ']' } else { '}' }); i += 2; continue;
            }
            if closers.len > 0 && c == closers[closers.len - 1] {
                closers.pop(); i += 2;
                if closers.len == 0 { out.append(value[start..i]); start = i; }
                continue;
            }
        }
        i++;
    }
    format_replaced(out, value[start..], "|", "{{!}}");
}

fn flavour_text(raw: u8[:]) -> u8[>..] {
    var text: u8[>..] = [];
    var depth = 0;
    var at = 0;
    while at < raw.len {
        if raw[at] == '<' {
            let end = find(raw[at..], ">{");
            if end > 0 && !contains(raw[at + 1..at + end], '<') { depth++; at += end + 2; continue; }
        }
        if raw[at] == '}' && depth > 0 { depth--; }
        else if raw[at] == '\n' { text.append("<br>"); }
        else if raw[at] != '\r' { text.push(raw[at]); }
        at++;
    }
    return text;
}
