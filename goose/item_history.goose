import std;

// Match consecutive words, not substrings or a common suffix of an item name.
fn history_words(text: u8[:]) -> u8[>..] {
    var result = str(" ");
    var at = 0;
    while at < text.len {
        let start = at;
        while at < text.len && (digit(text[at]) || (text[at] >= 'a' && text[at] <= 'z')) { at++; }
        let token = text[start..at];
        if token.len > 0 {
            let plural = token.len > 3 && ends_with(token, "s") && !ends_with(token, "ss");
            result.append(if plural { token[..token.len - 1] } else { token }); result.push(' ');
        }
        if starts_with(text[at..], "'s") { at += 2; } else { at++; }
    }
    return result;
}
fn removal_line(text: u8[:], item: u8[:]) -> bool {
    if text == "drop disabled." || text == "removed from the game." || text == "no longer in game." || starts_with(text, "can no longer be found.") { return true; }
    for prefix in ["fixed ", "a bug ", "an bug "] { if starts_with(text, prefix) { return false; } }
    let words_only = history_words(text);
    if !starts_with(words_only, " the item ") && !starts_with(words_only, " this item ") && (item.len < 2 || find(words_only, item) < 0) { return false; }
    for phrase in [" no longer drop ", " no longer be obtained ", " no longer be found ", " no longer obtainable ", " no longer in game ", " is unable to drop ", " are unable to drop ", " has been removed ", " have been removed ", " has been disabled ", " have been disabled ", " disabled from dropping ", " will be deleted ", " mark the removal of "] {
        if find(words_only, phrase) >= 0 { return true; }
    }
    return false;
}

// Only top-level history rows provide evidence. A later reintroduction
// anywhere in active history invalidates even a correctly dated removal.
fn has_removal_note(article: u8[:], version: u8[:], name: u8[:], released: i64 = 0, build: i64 = 0) -> bool {
    let item = history_words(folded(name));
    var section = false;
    var depth = 0;
    var row = false;
    var selected = false;
    var found = false;
    var at = 0;
    var bullet = false;
    var text: u8[>..] = [];
    while at < article.len {
        let rest = article[at..];
        if rest[0] == '<' {
            let n = literal_end(rest);
            if n > 0 { at += n; continue; }
            let end = find(rest, ">");
            if end < 0 { return false; }
            let tag = folded(rest[..end + 1]);
            if starts_with(tag, "<span ") || starts_with(tag, "<div ") {
                if find(tag, "hidden") >= 0 || find(tag, "display") >= 0 || find(tag, "invisible") >= 0 || find(tag, "d-none") >= 0 {
                    let close = if starts_with(tag, "<div ") { "</div>" } else { "</span>" };
                    let finish = find(rest, close);
                    if finish < 0 { return false; }
                    at += finish + close.len; continue;
                }
            }
            if tag != "</span>" && tag != "<span>" && !starts_with(tag, "<span style=\"color:") { return false; }
            if find(tag, "hidden") >= 0 || find(tag, ";") >= 0 || find(tag, "display") >= 0 { return false; }
            at += end + 1; continue;
        }
        if starts_with(rest, "{{") {
            if depth == 0 && section {
                let kind, body, ok = split_once(rest[2..], '|');
                if ok && folded(trim(kind)) == "version history table row" {
                    let date, content, valid = split_once(body, '|');
                    if !valid { return false; }
                    row = true; selected = trim(date) == version;
                    if version.len == 0 {
                        let key = history_version(trim(date));
                        selected = key > released && key <= build;
                    }
                    at += kind.len + date.len + 4; depth = 1; continue;
                }
            }
            depth++; at += 2; continue;
        }
        let closing = starts_with(rest, "}}");
        if depth == 0 && (at == 0 || article[at - 1] == '\n') && starts_with(rest, "==") && !starts_with(rest, "===") {
            let heading, tail, ok = split_once(rest, '\n');
            let title = folded(trim(heading));
            section = title == "==version history==" || title == "==legacy variants==";
        }
        if row && depth == 1 {
            if bullet && (rest[0] == '\n' || closing) {
                let line = folded(trim(text));
                for marker in ["reintroduced", "drop enabled", "obtainable again", "available again", "re-enabled", "reenabled"] { if find(line, marker) >= 0 { return false; } }
                if selected && removal_line(line, item) { found = true; }
                text.clear(); bullet = false;
            } else if rest[0] == '*' && at > 0 && article[at - 1] == '\n' { bullet = true; }
            else if bullet { text.push(rest[0]); }
        }
        if closing {
            if depth == 0 { return false; }
            depth--; if depth == 0 { row = false; }
            at += 2;
        } else { at++; }
    }
    return depth == 0 && found;
}

// Article versions use three components plus a letter. A full client build
// with a nonzero fourth or later component follows all suffixes of its patch.
fn history_version(version: u8[:], client: bool = false) -> i64 {
    if version.len == 0 { return -1; }
    let last = version[version.len - 1];
    let suffix = if last >= 'a' && last <= 'z' { last - 'a' + 1 } else { 0 };
    let parts = split(version[..version.len - (if suffix > 0 { 1 } else { 0 })], '.');
    if parts.len != 3 && (!client || parts.len < 2 || parts.len > 6) { return -1; }
    var result = 0;
    var revision = false;
    for part, i in parts {
        if part.len == 0 || part.len > 4 || !(all(part) { digit(it) }) { return -1; }
        let n, ok = parse_int(part);
        if !ok { return -1; }
        if i < 3 { result = result * 10000 + n; } else if n > 0 { revision = true; }
    }
    if parts.len == 2 { result *= 10000; }
    return result * 32 + (if revision { 31 } else { suffix });
}
fn retired_item(source: u8[:], article: u8[:], build: u8[:]) -> bool {
    var before: GemField[>..] = [];
    var after:  GemField[>..] = [];
    if project_item_article(article, before).len > 0 || project_item_article(source, after, true).len > 0 { return false; }
    for key in ["name", "metadata_id", "class_id"] {
        let value = gem_value(before, key);
        if value.len == 0 || value != gem_value(after, key) { return false; }
    }
    if gem_value(before, "base_item").len > 0 || (any(before) { it.key == "rarity_id" && it.value != "normal" }) { return false; }
    var historical = false;
    var at = 0;
    while at < article.len {
        let rest = article[at..];
        if rest[0] == '<' { let n = literal_end(rest); if n > 0 { at += n; continue; } }
        if starts_with(rest, "{{") {
            var end = 2;
            while end < rest.len && !contains("{|}", rest[end]) { end++; }
            let tag = folded(trim(rest[2..end]));
            if tag == "unreleased" || tag == "nobots" || tag == "bots" { return false; }
            if tag == "historical content" || tag == "historical_content" { historical = true; }
        }
        at++;
    }
    let available = folded(gem_value(before, "is_in_game"));
    let drops = folded(gem_value(before, "drop_enabled"));
    let unavailable = command_word("false no 0", available);
    if !unavailable && drops != "false" { return false; }
    if historical && (command_word("true yes 1", available) || command_word("true yes 1", drops)) { return false; }
    let limit = history_version(build, true);
    if limit < 0 { return false; }
    let released = gem_value(before, "release_version");
    let removed = gem_value(before, "removal_version");
    if released.len == 0 { return removed.len == 0 && !historical && unavailable; }
    let start = history_version(released);
    if start < 0 || start > limit { return false; }
    if removed.len > 0 {
        let end = history_version(removed);
        if end <= start || end > limit { return false; }
    } else if !historical { return unavailable; }
    return has_removal_note(article, removed, gem_value(before, "name"), start, limit);
}
