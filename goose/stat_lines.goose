import std;

fn add_csd(book: game::Descriptions&, path: u8[:], lang: u8[:], raw: u8[:]) {
    let text, ok = game::stat_text(raw, true);
    if !ok || !book.index_text(path, text, lang) {
        fail(str(path, ": invalid UTF-16 stat description", if book.error.len > 0 { " near " } else { "" }, book.error));
    }
}

fn custom_descriptions(book: game::Descriptions&, first: bool, lang: u8[:]) {
    book.custom = book.files.len;
    let raw = if first { embed_file("../pypoe/resources/poe1/custom_descriptions.txt") } else { embed_file("../pypoe/resources/poe2/custom_descriptions.txt") };
    add_csd(book, "custom", lang, raw);
}

recursive fn load_csd(book: game::Descriptions&, root: u8[:], path: u8[:], lang: u8[:], idx: storage::Index&, depth: i64 = 0) -> i64 {
    let existing = book.source(path);
    if existing >= 0 {
        if book.files[existing].loading { fail(str("Cyclic translation include: ", path)); }
        return existing;
    }
    if depth > 64 || !storage::safe(path) || !ends_with(path, ".csd") { fail(str("Invalid stat description path: ", path)); }
    let file = book.files.len;
    {
        var raw: u8[>..] = [];
        var present = false;
        if !storage::load_checked(root, path, idx, raw, present) && (present || depth == 0 || !storage::extract(root, path, raw)) { fail(str("Cannot read ", path)); }
        add_csd(book, path, lang, raw);
    }
    book.files[file].loading = true;
    for parent in book.files[file].includes { load_csd(book, root, parent, lang, idx, depth + 1); }
    book.files[file].loading = false;
    return file;
}

struct StatContext {
    first:   bool, book: game::Descriptions&, links: game::Links&,
    strings: game::Table, clients: game::RowIndex&, lookups: Quantifiers&,
}

fn client_text(ctx: StatContext&, name: u8[:]) -> u8[>..] {
    if ctx.clients.count() == 0 && !ctx.clients.build(ctx.strings, ctx.strings.column("Id")) { fail("Invalid ClientStrings index."); }
    let row = ctx.clients.lookup(name);
    if row < 0 { fail(str("Unknown client string: ", name)); }
    return text_at(ctx.strings, row, "Text");
}

fn csd_path(first: bool, name: u8[:]) -> u8[>..] {
    return str(if first { "Metadata/StatDescriptions/" } else { "Data/StatDescriptions/" }, name);
}

fn visible_stat(text: u8[:]) -> const u8[:] {
    if starts_with(text, "<") && ends_with(text, "}}") {
        let marker = find(text, ">{{");
        if marker > 1 && marker + 5 < text.len { return text[marker + 3..text.len - 2]; }
    }
    return text;
}

fn clean_runes(text: u8[:]) -> u8[>..] {
    var out:  u8[>..]     = [];
    var rest: const u8[:] = text;
    loop {
        let before, after, more = split_once(rest, "<<ExpedRune");
        if !more { out.append(rest); break; }
        let icon, tail, closed = split_once(after, ">>");
        if !closed || icon.len == 0 || contains(icon, ' ') { out.append(rest); break; }
        out.append(before);
        rest = tail;
        while rest.len > 0 && contains(" \n\t\r", rest[0]) { rest = rest[1..]; }
    }
    return out;
}

fn stat_line(ctx: StatContext&, group: i64, stats: game::Stat[:], standalone: bool, raw: bool, quality: bool = false) -> u8[>..] {
    var low: i64[>..] = []; var high: i64[>..] = [];
    let rule, missing = game::select_rule(ctx.book.groups[group], stats, quality, low, high);
    if rule.bounds.len == 0 { return str(""); }
    var replacement: u8[>..] = [];
    var hidden = false;
    var labels: game::StatLabel[>..] = [];
    var bytes:  u8[>..]              = []; var numeric: u8[>..] = [];
    var veiled: const u8[:]          = rule.modifiers[..0];
    if rule.modifiers.len > 0 {
        let parts = words(rule.modifiers);
        if (any(parts) { ctx.lookups.rules.contains(it) }) {
            ctx.lookups.lookup_slots(rule.modifiers, low, high, labels, bytes, numeric);
        }
        for part, j in parts {
            if part == "custom_hidden" { hidden = true; }
            if j + 1 == parts.len { break; }
            if part == "custom_client_string" { replacement.append(ctx.client_text(parts[j + 1])); }
            if part == "custom_veiled" { veiled = parts[j + 1]; }
        }
    }
    let template = if replacement.len > 0 { replacement[..] } else { rule.template };
    let text, ok = game::render_stat(template, if labels.len > 0 { numeric[..] } else { rule.modifiers }, low, high, standalone, missing, false, labels);
    if !ok { fail(str("Invalid translation for ", ctx.book.groups[group].ids[0], " (", rule.modifiers, ")")); }
    if raw || text.len == 0 { return text; }
    var line = str(visible_stat(text));
    if hidden { line.append(" (Hidden)"); }
    if !ctx.first { return line; }
    if veiled.len == 0 { return ctx.links.english(ctx.links.keywords(line, true)); }
    let markup = str("{{Veiled|", veiled, "|", line, "}}");
    return ctx.links.english(ctx.links.keywords(markup, true));
}

fn append_stat(lines: u8[>..]&, value: u8[:]) {
    if value.len == 0 { return; }
    if lines.len > 0 { lines.append("<br>"); }
    format_replaced(lines, value, "\n", "<br>");
}

fn contains_id(ids: const u8[:][:], id: u8[:]) -> bool {
    for item in ids { if item == id { return true; } }
    return false;
}

fn collect_omitted(book: game::Descriptions&, groups: i64[:], stats: game::Stat[:], out: const u8[:][>..]&) {
    for g in groups {
        for id in book.groups[g].ids {
            var present = false;
            for stat in stats { if stat.id == id || game::stat_alias(stat.id) == id { present = true; break; } }
            if !present && !contains_id(out, id) { out.push(id); }
        }
    }
}

fn report_assumed(issues: u8[>..]&, ids: const u8[:][>..]&) {
    if ids.len == 0 { return; }
    var sorted: const u8[:][>..] = [];
    for id in ids { sorted.push(id); }
    sort(sorted) { a, b => compare(a, b) < 0 };
    var reason = str("Translation assumed zero for missing inputs: ");
    for id, i in sorted { if i > 0 { reason.append(", "); } reason.append(id); }
    if !has_issue(issues, reason) { add_issue(issues, reason); }
}

fn merged_describes(book: game::Descriptions&, file: i64, id: u8[:], quality: bool) -> bool {
    var found: i64[>..] = [];
    return !game::merged_lookup(book, file, id, quality, found) && found.len > 0;
}

struct StatLine { id: i64, text: const u8[:] }
fn stats_text(ctx: StatContext&, file: i64, stats: game::Stat[:], standalone: bool, issues: u8[>..]&, private: const u8[:][:], monster: i64 = -1, quality: bool = false) -> u8[>..] {
    var hits:            i64[>..]         = [];
    var missing:         const u8[:][>..] = [];
    var suppressed_keys: const u8[:][>..] = [];
    var found:           i64[>..]         = [];
    for stat in stats {
        if stat.low == 0 && stat.high == 0 { continue; }
        found.clear();
        let id = game::stat_alias(stat.id);
        let suppressed = game::merged_lookup(ctx.book, file, id, quality, found);
        if suppressed || found.len == 0 {
            missing.push(id);
            if suppressed { suppressed_keys.push(id); }
        } else { for entry in found { if !contains(hits, entry) { hits.push(entry); } } }
    }
    var defaults: i64[>..] = [];
    if monster >= 0 { ctx.book.match_groups(monster, stats, quality, defaults); }
    if !standalone {
        var omitted: const u8[:][>..] = [];
        collect_omitted(ctx.book, hits[..], stats, omitted);
        report_assumed(issues, omitted);
        if monster >= 0 {
            var base_omitted: const u8[:][>..] = [];
            collect_omitted(ctx.book, defaults[..], stats, base_omitted);
            report_assumed(issues, base_omitted);
        }
    }
    var covered: const u8[:][>..] = [];
    if monster >= 0 {
        for g in defaults {
            let ids = ctx.book.groups[g].ids;
            var blocked = false;
            for id in ids { if contains_id(suppressed_keys[..], id) { blocked = true; break; } }
            if blocked { continue; }
            var hit_missing = false;
            for id in ids { if contains_id(missing[..], id) { hit_missing = true; break; } }
            if hit_missing { for id in ids { if !contains_id(covered[..], id) { covered.push(id); } } }
        }
    }
    var report: const u8[:][>..] = [];
    for id in missing {
        if contains_id(covered[..], id) || contains_id(suppressed_keys[..], id) { continue; }
        var exempt = false;
        if standalone || contains_id(private, id) {
            if !merged_describes(ctx.book, file, id, true) { exempt = true; }
        }
        if !exempt { report.push(id); }
    }
    if report.len > 0 {
        var reason = str("Missing translation for ");
        for id, i in report { if i > 0 { reason.append(", "); } reason.append(id); }
        add_issue(issues, reason);
    }
    var out: u8[>..] = [];
    if monster < 0 {
        for hit in hits { append_stat(out, ctx.stat_line(hit, stats, standalone, false, quality)); }
    } else {
        var entries: StatLine[>..] = [];
        var bytes:   u8[>..]       = [];
        fn hidden(text: u8[:]) -> u8[>..] {
            if text.len == 0 { return str(""); }
            if ctx.first { return str(ctx.links.english(text), " (Hidden)"); }
            return str(text, " (Hidden)");
        }
        for normal in defaults {
            let group = ctx.book.groups[normal];
            var skip = false;
            for id in group.ids { if ctx.book.suppresses(file, id) { skip = true; } }
            if skip { continue; }
            let expected = ctx.stat_line(normal, stats, standalone, true);
            var found = false;
            for hit in hits {
                if !game::same_ids(ctx.book.groups[hit], group) { continue; }
                let actual = ctx.stat_line(hit, stats, standalone, true);
                let label = if expected.len > 0 && actual.len > 0 && expected != actual { str("<span class=\"tooltip\" title=\"", expected, "\">", actual, "</span>") } else { hidden(actual) };
                entries.push(StatLine { hit, retain(bytes, label) });
                found = true;
            }
            if !found && expected.len > 0 { entries.push(StatLine { -1, retain(bytes, hidden(expected)) }); }
        }
        var position = 0;
        for hit in hits {
            var found = false;
            for entry, i in entries { if entry.id == hit { position = i + 1; found = true; break; } }
            if found { continue; }
            let actual = ctx.stat_line(hit, stats, standalone, true);
            let line = if ctx.first { ctx.links.english(ctx.links.keywords(actual, true)) } else { str(actual) };
            entries.push(StatLine { hit, retain(bytes, line) });
            var j = entries.len - 1;
            let move = entries[j];
            while j > position { entries[j] = entries[j - 1]; j--; }
            entries[position] = move;
            position++;
        }
        for entry in entries { append_stat(out, entry.text); }
    }
    if ctx.first { return out; }
    return ctx.links.keywords(clean_runes(out), false);
}
