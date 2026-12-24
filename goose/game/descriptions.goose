namespace game;
import std;
import dictionary;

struct Stat { id: const u8[:], low: i64, high: i64 }
struct StatRule {
    bounds: const (StatBound&)[:], template: const u8[:] = "", modifiers: const u8[:] = "", quality: bool = false,
}
struct StatGroup { ids: const u8[:][:], rules: StatRule[:], quality: bool, signature: u64 }
struct StatLink { source: i64, group: i64, next: i64 }
struct StatFile { name: const u8[:], includes: const u8[:][:], first: i64, stop: i64, loading: bool = false }

// Keep only the selected locale. Links let a stat participate in several
// compound descriptions without copying rules into each including file.
root struct Descriptions {
    bytes:     u8[>..]                      = [],
    names:     const u8[:][>..]             = [],
    limits:    StatBound[>..]               = [],
    operands:  StatBound&[>..]              = [],
    limit_ids: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    rules:     StatRule[>..]                = [],
    groups:    StatGroup[>..]               = [],
    files:     StatFile[>..]                = [],
    paths:     const u8[:][>..]             = [],
    links:     StatLink[>..]                = [],
    sources:   dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    heads:     dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    error:     const u8[:]                  = "",
    custom:    i64                          = -1,
}

fn save(book: Descriptions&, text: u8[:]) -> const u8[:] {
    let at = book.bytes.len;
    book.bytes.append(text);
    return book.bytes[at..];
}

fn bound(book: Descriptions&, token: u8[:]) -> StatBound& {
    let existing = book.limit_ids.get(token);
    if existing { return book.limits[existing]; }
    book.limit_ids.insert(book.save(token), book.limits.len);
    return book.limits.push(compile_bound(token));
}

fn source(book: Descriptions&, name: u8[:]) -> i64 {
    let row = book.sources.get(name);
    if row { return row; }
    return -1;
}

fn head(book: Descriptions&, id: u8[:]) -> i64 {
    let idx = book.heads.get(id);
    if idx { return idx; }
    return -1;
}

fn link(book: Descriptions&, file: i64, id: u8[:], group: i64) {
    book.links.push(StatLink { file, group, book.head(id) });
    book.heads.insert(id, book.links.len - 1);
}

// A file can arrive in one UTF-8 slice or several UTF-16 batches. Publish
// its include list and group range only after the entire input succeeds.
fn index_file<F>(book: Descriptions&, path: u8[:]) -> bool {
    let file = book.files.len;
    let parents = book.paths.len;
    let first_group = book.groups.len;
    if !F() { return false; }
    let saved = book.save(path);
    book.sources.insert(saved, file);
    book.files.push(StatFile { saved, book.paths[parents..], first_group, book.groups.len });
    book.error = "";
    return true;
}

fn index_text(book: Descriptions&, path: u8[:], text: u8[:], language: u8[:]) -> bool {
    return book.index_file(path) { book.index_groups(text, language) };
}

fn index_utf16(book: Descriptions&, path: u8[:], data: u8[:], language: u8[:]) -> bool {
    if data.len % 2 != 0 { return false; }
    var pos = if starts_with(data, "\xff\xfe") { 2 } else { 0 };
    return book.index_file(path) {
        while pos < data.len {
            // End at a complete description so translation overrides and
            // signatures always include every locale, even for long rules.
            var end = min(data.len, pos + 262144);
            while end < data.len {
                if data[end - 2] == '\n' && data[end - 1] == 0 &&
                   starts_with(data[end..], "d\x00e\x00s\x00c\x00r\x00i\x00p\x00t\x00i\x00o\x00n\x00") { break; }
                end += 2;
            }
            let text, ok = utf16(data[..end], pos, false, false);
            if !ok || !book.index_groups(text, language) { return false; }
        }
        true
    };
}

fn index_groups(book: Descriptions&, text: u8[:], language: u8[:]) -> bool {
    let file = book.files.len;
    var input: const u8[:] = text;
    var offset = 0;
    fn line() -> const u8[:] {
        while input.len > 0 {
            offset = text.len - input.len;
            let raw, rest, more = split_once(input, '\n');
            input = rest;
            let value = trim(raw);
            if starts_with(value, "no_description ") && is_space(raw[0]) { continue; }
            if value.len > 0 && !starts_with(value, "//") { return value; }
        }
        offset = text.len;
        return text[..0];
    }
    var token = line();
    while token.len > 0 {
        if starts_with(token, "include \"") && ends_with(token, "\"") && token.len > 10 {
            book.paths.push(book.save(token[9..token.len - 1]));
            token = line(); continue;
        }
        if token == "no_description" || token == "no_identifiers" || token == "has_identifiers" { token = line(); continue; }
        // The legacy translator recognizes ordinary descriptions, not
        // handed combat popup rows. Skip their body as a distinct block.
        if starts_with(token, "handed_description ") {
            token = line();
            while token.len > 0 && token != "description" && !starts_with(token, "description ") &&
                  !starts_with(token, "handed_description ") && !starts_with(token, "include ") &&
                  !starts_with(token, "no_description ") { token = line(); }
            continue;
        }
        if starts_with(token, "no_description ") {
            let id = book.save(trim(token[15..]));
            book.link(file, id, -1);
            token = line(); continue;
        }
        if starts_with(token, "\"") && ends_with(token, "\"") { token = line(); continue; }
        if token != "description" && !starts_with(token, "description ") { book.error = book.save(token[..min(90, token.len)]); return false; }
        let start_line = offset;
        let header = words(line());
        if header.len < 2 { return false; }
        let count, valid = parse_int(header[0]);
        if !valid || count != header.len - 1 || count > 64 { return false; }
        let start = book.names.len;
        for id in header[1..] { book.names.push(book.save(id)); }
        let ids = book.names[start..];
        book.error = ids[0];
        var first = book.rules.len;
        var keep = true;
        var restricted = true;
        var quality_only = false;
        var english = true;
        loop {
            let n, ok = parse_int(line());
            if !ok || n < 0 { return false; }
            for j in n {
                let row = line();
                if row.len == 0 { return false; }
                if !keep { continue; }
                let bounds, rest, quoted = split_once(row, '"');
                let template, tail, closed = split_once(rest, '"');
                let fields = words(bounds);
                if !quoted || !closed || fields.len < count { return false; }
                let quality = any(fields[count..]) { it == "gem_quality" };
                if english {
                    if fields.len == count { restricted = false; }
                    if quality { quality_only = true; }
                }
                if !quality && fields.len != count { continue; }
                let at = book.operands.len;
                for bound in fields[..count] { book.operands.push(book.bound(bound)); }
                book.rules.push(StatRule { book.operands[at..], book.save(template), book.save(trim(tail)), quality });
            }
            token = line();
            // The declared count wins over trailing variants in legacy files.
            while token.len > 0 && contains("#!-0123456789", token[0]) { token = line(); }
            if !starts_with(token, "lang \"") || token.len < 7 || !ends_with(token, "\"") { break; }
            keep = token[6..token.len - 1] == language;
            english = false;
            if keep { first = book.rules.len; }
        }
        if english && restricted && !quality_only { continue; }
        for id in ids { book.link(file, id, book.groups.len); }
        book.groups.push(StatGroup { ids, book.rules[first..], restricted && quality_only, hash(trim(text[start_line..offset])) });
    }
    return true;
}

fn stat_alias(id: u8[:]) -> const u8[:] {
    if id == "corrosive_shroud_maximum_stored_poison_damage" { return "virtual_plague_bearer_maximum_stored_poison_damage"; }
    return id;
}

// An include shares its parent's order until a genuinely different
// description replaces it. Suppressing one tag removes the whole group.
recursive fn inherited_groups(book: Descriptions&, file: i64, id: u8[:], hits: i64[>..]&, before: i64, depth: i64) -> bool {
    if file < 0 || depth > 64 { return false; }
    var suppressed = false;
    for parent in book.files[file].includes {
        if book.inherited_groups(book.source(parent), id, hits, before, depth + 1) { suppressed = true; }
    }
    let inherited = hits.len;
    var pos = book.head(id);
    while pos >= 0 {
        let entry = book.links[pos]; pos = entry.next;
        if entry.source != file { continue; }
        if entry.group < 0 { suppressed = true; break; }
        hits.push(entry.group);
    }
    // Local links are newest first. Process them in file order.
    for i in (hits.len - inherited) / 2 {
        let n = hits[inherited + i];
        hits[inherited + i] = hits[hits.len - 1 - i];
        hits[hits.len - 1 - i] = n;
    }
    var end = before;
    for i in before..hits.len {
        let group = book.groups[hits[i]];
        if i < inherited && (any(group.ids) { key => book.masked(file, key) }) { continue; }
        var k = before;
        while k < end {
            let other = book.groups[hits[k]];
            if other.quality == group.quality && same_ids(other, group) { break; }
            k++;
        }
        if k == end || book.groups[hits[k]].signature != group.signature { hits[k] = hits[i]; }
        if k == end { end++; }
    }
    while hits.len > end { hits.pop(); }
    return suppressed && hits.len == before;
}

fn lookup_groups(book: Descriptions&, file: i64, id: u8[:], quality: bool, hits: i64[>..]&) -> bool {
    let before = hits.len;
    let suppressed = book.inherited_groups(file, id, hits, before, 0);
    let special = quality && (any(hits[before..]) { book.groups[it].quality });
    var end = before;
    for hit in hits[before..] {
        if book.groups[hit].quality == special { hits[end] = hit; end++; }
    }
    while hits.len > end { hits.pop(); }
    return suppressed;
}

fn suppresses(book: Descriptions&, file: i64, id: u8[:]) -> bool {
    var hits: i64[>..] = [];
    return book.lookup_groups(file, id, false, hits);
}

fn same_ids(a: StatGroup, b: StatGroup) -> bool {
    if a.ids.len != b.ids.len { return false; }
    for id, i in a.ids { if b.ids[i] != id { return false; } }
    return true;
}

fn masked(book: Descriptions&, file: i64, id: u8[:]) -> bool {
    var pos = book.head(id);
    while pos >= 0 {
        let link = book.links[pos];
        if link.source == file && link.group < 0 { return true; }
        pos = link.next;
    }
    return false;
}

// Merge one file and its custom overrides. True means a no_description masks it.
fn merged_lookup(book: Descriptions&, file: i64, id: u8[:], quality: bool, found: i64[>..]&) -> bool {
    if book.lookup_groups(file, id, quality, found) { return true; }
    if book.custom >= 0 && !book.masked(file, id) {
        var extra: i64[>..] = [];
        if book.lookup_groups(book.custom, id, quality, extra) { return true; }
        for entry in extra {
            var same = -1;
            for hit, j in found { if same_ids(book.groups[hit], book.groups[entry]) { same = j; break; } }
            if same >= 0 { found[same] = entry; } else { found.push(entry); }
        }
    }
    return false;
}

fn match_groups(book: Descriptions&, file: i64, stats: Stat[:], quality: bool, hits: i64[>..]&) {
    for stat in stats {
        if stat.low == 0 && stat.high == 0 { continue; }
        var found: i64[>..] = [];
        let id = stat_alias(stat.id);
        if merged_lookup(book, file, id, quality, found) { continue; }
        for entry in found { if !contains(hits, entry) { hits.push(entry); } }
    }
}

fn select_rule(group: StatGroup, stats: Stat[:], quality: bool, low: i64[>..]&, high: i64[>..]&, quality_mask: u64 = 0, quality_divisor: f64 = 50) -> StatRule, u64 {
    var missing: u64 = 0;
    for id, i in group.ids {
        var index = -1;
        for stat, k in stats { if stat_alias(stat.id) == id { index = k; } }
        if index < 0 { missing |= (1 as u64) << i; low.push(0); high.push(0); }
        else { low.push(stats[index].low); high.push(stats[index].high); }
    }
    var chosen = default<StatRule>();
    let cap = 3 * group.ids.len;
    let ceiling = if quality { 2 * cap } else { cap };
    var best = 0;
    for rule in group.rules {
        if rule.quality && !quality { continue; }
        var score = if rule.quality { cap } else { 0 };
        for bound, i in rule.bounds {
            let amount = if high[i] == 0 { low[i] } else { high[i] };
            let value = if quality_slot(quality_mask, i) { bound.rating(amount / quality_divisor) } else { bound.rating(amount) };
            if value <= 0 { score = -1; break; }
            score += value;
        }
        if score == ceiling { return rule, missing; }
        if score > best { chosen = rule; best = score; }
    }
    return chosen, missing;
}
