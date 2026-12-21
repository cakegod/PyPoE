namespace game;
import std;
import dictionary;

struct Stat { id: const u8[:], low: i64, high: i64 }
struct StatRule {
    bounds: const u8[:][:], template: const u8[:] = "", modifiers: const u8[:] = "", quality: bool = false,
}
struct StatGroup { ids: const u8[:][:], rules: StatRule[:], quality: bool }
struct StatLink { source: i64, group: i64, next: i64 }
struct StatFile { name: const u8[:], includes: const u8[:][:], loading: bool = false }

// Keep only the selected locale. Links let a stat participate in several
// compound descriptions without copying rules into each including file.
root struct Descriptions {
    bytes:  u8[>..]                      = [],
    names:  const u8[:][>..]             = [],
    rules:  StatRule[>..]                = [],
    groups: StatGroup[>..]               = [],
    files:  StatFile[>..]                = [],
    paths:  const u8[:][>..]             = [],
    links:  StatLink[>..]                = [],
    heads:  dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    error:  const u8[:]                  = "",
    custom: i64                          = -1,
}

fn save(book: Descriptions&, text: u8[:]) -> const u8[:] {
    let at = book.bytes.len;
    book.bytes.append(text);
    return book.bytes[at..];
}

fn source(book: Descriptions&, name: u8[:]) -> i64 {
    for f, i in book.files { if f.name == name { return i; } }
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

fn index_text(book: Descriptions&, path: u8[:], text: u8[:], language: u8[:]) -> bool {
    let file = book.files.len;
    let parents = book.paths.len;
    var input: const u8[:] = text;
    fn line() -> const u8[:] {
        while input.len > 0 {
            let raw, rest, more = split_once(input, '\n');
            input = rest;
            let value = trim(raw);
            if value.len > 0 && !starts_with(value, "//") { return value; }
        }
        return text[..0];
    }
    var token = line();
    while token.len > 0 {
        if starts_with(token, "include \"") && ends_with(token, "\"") && token.len > 10 {
            book.paths.push(book.save(token[9..token.len - 1]));
            token = line(); continue;
        }
        if token == "no_description" { token = line(); continue; }
        if starts_with(token, "no_description ") {
            let id = book.save(trim(token[15..]));
            book.link(file, id, -1);
            token = line(); continue;
        }
        if starts_with(token, "\"") && ends_with(token, "\"") { token = line(); continue; }
        if token != "description" && !starts_with(token, "description ") { book.error = book.save("description"); return false; }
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
        var quality_only = true;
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
                if !quality { quality_only = false; }
                let at = book.names.len;
                for bound in fields[..count] { book.names.push(book.save(bound)); }
                book.rules.push(StatRule { book.names[at..], book.save(template), book.save(trim(tail)), quality });
            }
            token = line();
            // The declared count wins over trailing variants in legacy files.
            while token.len > 0 && contains("#!-0123456789", token[0]) { token = line(); }
            if !starts_with(token, "lang \"") || token.len < 7 || !ends_with(token, "\"") { break; }
            keep = token[6..token.len - 1] == language;
            if keep { first = book.rules.len; quality_only = true; }
        }
        for id in ids { book.link(file, id, book.groups.len); }
        book.groups.push(StatGroup { ids, book.rules[first..], quality_only });
    }
    book.files.push(StatFile { book.save(path), book.paths[parents..] });
    book.error = "";
    return true;
}

fn stat_alias(id: u8[:]) -> const u8[:] {
    if id == "corrosive_shroud_maximum_stored_poison_damage" { return "virtual_plague_bearer_maximum_stored_poison_damage"; }
    return id;
}

recursive fn lookup_groups(book: Descriptions&, file: i64, id: u8[:], quality: bool, hits: i64[>..]&, depth: i64 = 0) -> bool {
    if file < 0 || depth > book.files.len { return false; }
    let before = hits.len;
    var pos = book.head(id);
    var special = false;
    while pos >= 0 {
        let entry = book.links[pos]; pos = entry.next;
        if entry.source != file { continue; }
        if entry.group < 0 { if hits.len == before { return true; } break; }
        let only = book.groups[entry.group].quality;
        if only && quality && !special {
            while hits.len > before { hits.pop(); }
            special = true;
        }
        if only == special {
            var replaced = false;
            for hit in hits[before..] {
                if same_ids(book.groups[hit], book.groups[entry.group]) { replaced = true; break; }
            }
            if !replaced { hits.push(entry.group); }
        }
    }
    if hits.len > before {
        for i in (hits.len - before) / 2 {
            let n = hits[before + i];
            hits[before + i] = hits[hits.len - 1 - i];
            hits[hits.len - 1 - i] = n;
        }
        return false;
    }
    for parent in book.files[file].includes {
        if book.lookup_groups(book.source(parent), id, quality, hits, depth + 1) { return true; }
        if hits.len > before { break; }
    }
    return false;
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

fn select_rule(group: StatGroup, stats: Stat[:], quality: bool, low: i64[>..]&, high: i64[>..]&) -> StatRule, u64 {
    var missing: u64 = 0;
    for id, i in group.ids {
        var index = -1;
        for stat, k in stats { if stat_alias(stat.id) == id { index = k; } }
        if index < 0 { missing |= (1 as u64) << i; low.push(0); high.push(0); }
        else { low.push(stats[index].low); high.push(stats[index].high); }
    }
    var chosen = StatRule { bounds: group.ids[..0] };
    var best = 0;
    for rule in group.rules {
        if rule.quality && !quality { continue; }
        var score = if rule.quality { 3 * group.ids.len } else { 0 };
        for bound, i in rule.bounds {
            if !accepts(bound, if high[i] == 0 { low[i] } else { high[i] }) { score = -1; break; }
            score += if bound == "#" { 1 } else if contains(bound, '#') { 2 } else { 3 };
        }
        if score > best { chosen = rule; best = score; }
    }
    return chosen, missing;
}
