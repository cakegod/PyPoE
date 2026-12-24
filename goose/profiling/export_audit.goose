namespace profiling;
import game from "../game";
import std;

// Compare decimal text in source units, without rounding away discrepancies.
// DAT int values and our largest scale (1000) fit comfortably in i64.
fn matches_number(text: u8[:], expected: i64, scale: i64) -> bool {
    let negative = starts_with(text, "-");
    let digits = text[if negative { 1 } else { 0 }..];
    if digits.len == 0 || digits[0] == '.' || digits[digits.len - 1] == '.' { return false; }
    var factor = scale; var value = 0; var fraction = false;
    for c in digits {
        if c == '.' && !fraction { fraction = true; continue; }
        if c < '0' || c > '9' || value > 4294967296 { return false; }
        if fraction && factor == 1 { if c != '0' { return false; } continue; }
        if fraction { factor /= 10; }
        value = value * 10 + (c - '0');
    }
    return (if negative { -value } else { value }) * factor == expected;
}

fn matches_cell(text: u8[:], table: game::Table&, row: i64, column: game::Column, element: i64, scale: i64) -> bool {
    let cells, ok = table.values(row, column);
    if !ok || cells.missing(element) { return false; }
    let n = cells.integer(element);
    if scale == -1 {
        // Milliseconds per attack → attacks/sec, rounded to hundredths.
        return n > 0 && matches_number(text, (200000 / n + 1) / 2, 100);
    }
    return matches_number(text, n, scale);
}

// Slots after the direct Stats list are owned by buff templates, not by
// spare StatNValue columns on the passive. Return -1 for an unresolved slot.
fn buff_slot(passives: game::Table&, buffs: game::Table&, row: i64, slot: i64) -> i64, i64 {
    let direct, ok = passives.list(row, passives.column("Stats"));
    let refs, valid = passives.list(row, passives.column("PassiveSkillBuffs"));
    if !ok || !valid || slot < direct.count { return -1, 0; }
    var remaining = slot - direct.count;
    for i in refs.count {
        let owner = refs.integer(i);
        let values, found = buffs.list(owner, buffs.column("Buff_StatValues"));
        if !found { return -1, 0; }
        if remaining < values.count { return owner, remaining; }
        remaining -= values.count;
    }
    return -1, 0;
}

fn level_numbers(text: u8[:], cells: game::Cells&, scale: i64, bonus: i64) -> bool {
    let values = split(text, ',');
    if cells.count != values.len || cells.count == 0 { return false; }
    for v, i in values {
        if cells.missing(i) || !matches_number(trim(v), cells.integer(i) + bonus, scale) { return false; }
    }
    return true;
}

fn excluded_passive(name: u8[:]) -> bool {
    return name.len == 0 || starts_with(name, "[DNT") || starts_with(name, "[UNUSED");
}

fn excluded_alternate(id: u8[:]) -> bool {
    for prefix in ["vaal_", "karui_", "maraketh_", "templar_", "eternal_"] { if starts_with(id, prefix) { return true; } }
    return false;
}

fn identity_status(fields: DraftFields&, slot: i64, expected: u8[:]) -> const u8[:] {
    let actual = fields.values.get(str("stat", slot, "_id"));
    if !actual { return "missing_stat"; }
    return if actual == expected { "matched" } else { "wrong_stat" };
}

// Presence only. Numeric equivalence is checked separately by the forward pass.
fn amount_status(fields: DraftFields&, slot: i64, suffix: u8[:], expected: i64) -> const u8[:] {
    if fields.values.contains(str("stat", slot, suffix)) { return "present"; }
    return if expected == 0 { "omitted_zero" } else { "missing_value" };
}

struct StatCoverage {
    checked: i64 = 0, lines: i64 = 0,
    slots:   i64 = 0, matched: i64 = 0, missing: i64 = 0, wrong: i64 = 0,
    present: i64 = 0, zeros: i64 = 0, gaps: i64 = 0, extra: i64 = 0, no_text: i64 = 0,
}

// Iterate physical links, not draft fields. The wiki packs populated modifier
// slots in order; buff definitions supply IDs, templates supply amounts.
fn check_slots(counts: StatCoverage&, topic: u8[:], tables: game::Table[:], row: i64, id: u8[:], fields: DraftFields&, book: game::Descriptions? = null, primary: i64 = -1, links: game::Links? = null) {
    var file = primary;
    let source = tables[0]; let stats = tables[tables.len - 1];
    let key = stats.column("Id"); var slot = 0;
    let public = stats.column("IsPublic");
    let text = fields.values.get("stat_text");
    var blank = false;
    var inputs: game::Stat[>..] = []; var names: u8[>..] = [];
    if topic == "mod" {
        for i in 1..9 {
            let link = source.cells(row, source.column(str("Stat", i)));
            if link.missing(0) { continue; }
            let name, ok = stats.text(link.integer(0), key); if !ok { abort(id); }
            let start = names.len; names.append(name);
            let low = source.cells(row, source.column(str("Stat", i, "Min")));
            let high = source.cells(row, source.column(str("Stat", i, "Max")));
            inputs.push(game::Stat { names[start..], low.integer(0), high.integer(0) });
        }
    }
    if book && file >= 0 && ends_with(book.files[file].name, "/map_stat_descriptions.csd") {
        let other = book.source("Data/StatDescriptions/endgame_map_stat_descriptions.csd");
        if other >= 0 {
            for stat in inputs {
                var hits: i64[>..] = [];
                book.lookup_groups(file, stat.id, false, hits);
                if hits.len > 0 { continue; }
                book.lookup_groups(other, stat.id, false, hits);
                if hits.len > 0 { file = other; break; }
            }
        }
    }
    fn identity(n: i64) {
        if n < 0 || n >= stats.count { abort(id); }
        let expected, ok = stats.text(n, key); if !ok || expected.len == 0 { abort(id); }
        slot++; counts.slots++;
        if !text || text.len == 0 {
            let flag = stats.cells(n, public);
            if flag.count != 1 { abort(id); }
            if flag.integer(0) != 0 {
                blank = true;
                let linked = topic == "mod" && buff_linked(source, tables[1], row, n);
                var details: u8[>..] = [];
                let status = if linked { "buff_linked" } else if book { rule_status(book, file, expected, inputs, details) } else { "unchecked" };
                print("public_without_text\t", topic, "\t", id, "\t", row, "\t", expected, "\t", slot, "\t", status);
                if topic == "mod" && (status == "empty_template" || status == "unmatched_conditions" || status == "matching_rule") {
                    let input = inputs[slot - 1];
                    let source_name = if book && file >= 0 { book.files[file].name } else { "-" };
                    print("blank_rule\t", id, "\t", slot, "\t", expected, "\t", input.low, "\t", input.high, "\t", source_name, "\t", status, "\t", details);
                }
            }
        }
        else if topic == "mod" && book && links {
            let input = inputs[slot - 1];
            let flag = stats.cells(n, public);
            if (input.low != 0 || input.high != 0) && !buff_linked(source, tables[1], row, n) {
                var details: u8[>..] = [];
                let status = rule_status(book, file, expected, inputs, details, links, text);
                if status == "matching_rule" { counts.checked++; counts.lines++; }
                else if flag.integer(0) != 0 || status == "line_not_found" {
                    counts.checked++;
                    let path = if file >= 0 { book.files[file].name } else { "-" };
                    var draft: u8[>..] = [];
                    if status == "line_not_found" || status == "unmatched_conditions" || status == "empty_template" {
                        for c in text { draft.push(if c == '\t' || c == '\n' || c == '\r' { ' ' } else { c }); }
                    }
                    print("partial_rule\t", id, "\t", slot, "\t", expected, "\t", input.low, "\t", input.high, "\t", path, "\t", status, "\t", details, "\t", draft);
                }
            }
        }
        let status = identity_status(fields, slot, expected);
        if status == "matched" { counts.matched++; return; }
        if status == "missing_stat" { counts.missing++; } else { counts.wrong++; }
        let actual = fields.values.get(str("stat", slot, "_id"));
        print(status, "\t", topic, "\t", id, "\t", row, "\t", slot, "\t", n, "\t", expected, "\t", if actual { actual } else { "-" });
    }
    fn amount(suffix: u8[:], xs: game::Cells, i: i64) {
        if xs.missing(i) { abort(id); }
        let n = xs.integer(i); let status = amount_status(fields, slot, suffix, n);
        if status == "present" { counts.present++; }
        else if status == "omitted_zero" { counts.zeros++; }
        else {
            counts.gaps++;
            print(status, "\t", topic, "\t", id, "\t", row, "\tstat", slot, suffix, "\t", n);
        }
    }
    if topic == "mod" {
        for i in 1..9 {
            let link = source.cells(row, source.column(str("Stat", i)));
            if link.count != 1 { abort(id); }
            if link.missing(0) { continue; }
            identity(link.integer(0));
            amount("_min", source.cells(row, source.column(str("Stat", i, "Min"))), 0);
            amount("_max", source.cells(row, source.column(str("Stat", i, "Max"))), 0);
        }
    } else if topic == "alternate" {
        let links, ok = source.list(row, source.column("Stats")); if !ok { abort(id); }
        for i in links.count {
            identity(links.integer(i));
            amount("_min", source.cells(row, source.column(str("Stat", i + 1, "Min"))), 0);
            amount("_max", source.cells(row, source.column(str("Stat", i + 1, "Max"))), 0);
        }
    } else {
        let direct, ok = source.list(row, source.column("Stats"));
        let refs, valid = source.list(row, source.column("PassiveSkillBuffs"));
        if !ok || !valid { abort(id); }
        for i in direct.count {
            identity(direct.integer(i));
            amount("_value", source.cells(row, source.column(str("Stat", i + 1, "Value"))), 0);
        }
        let buffs = tables[1]; let definitions = tables[2];
        for i in refs.count {
            let buff = refs.integer(i);
            let ref = buffs.cells(buff, buffs.column("BuffDefinition"));
            if ref.missing(0) { abort(id); }
            let links, found = definitions.list(ref.integer(0), definitions.column("Stats"));
            let amounts, readable = buffs.list(buff, buffs.column("Buff_StatValues"));
            if !found || !readable || amounts.count != links.count { abort(id); }
            for j in links.count { identity(links.integer(j)); amount("_value", amounts, j); }
        }
    }
    if blank { counts.no_text++; }
    for name in fields.names {
        if !starts_with(name, "stat") || !ends_with(name, "_id") || name.len < 8 { continue; }
        let n, ok = parse_int(name[4..name.len - 3]);
        if ok && (n <= 0 || n > slot) { counts.extra++; print("extra_stat\t", topic, "\t", id, "\t", row, "\t", n); }
    }
}

// Show the first failed operand per candidate, including absent companion
// stats that the client selector tests as zero.
fn rejected_inputs(out: u8[>..]&, group: game::StatGroup, low: i64[:], high: i64[:], missing: u64) {
    for rule in group.rules {
        if rule.quality { continue; }
        for bound, i in rule.bounds {
            let n = if high[i] == 0 { low[i] } else { high[i] };
            if bound.rating(n) > 0 { continue; }
            if out.len > 0 { out.push(';'); }
            format(out, group.ids[i], "=");
            if missing & ((1 as u64) << i) != 0 { out.append("missing"); } else { format(out, n); }
            format(out, ":", if bound.rank < 0 { "!" } else { "" }, bound.low, "..", bound.high);
            break;
        }
    }
}

fn rule_status(book: game::Descriptions&, file: i64, stat: u8[:], inputs: game::Stat[:], details: u8[>..]? = null, links: game::Links? = null, text: u8[:] = "") -> const u8[:] {
    if file < 0 { return "unchecked"; }
    var hits: i64[>..] = [];
    if book.lookup_groups(file, game::stat_alias(stat), false, hits) { return "suppressed"; }
    if hits.len == 0 { return "no_rule"; }
    var checked = false;
    var partial = false;
    var empty = false;
    for hit in hits {
        var low: i64[>..] = []; var high: i64[>..] = [];
        let rule, missing = game::select_rule(book.groups[hit], inputs, false, low, high);
        // An unmatched selector returns the default rule without bounds.
        if rule.bounds.len == 0 {
            if details { rejected_inputs(details, book.groups[hit], low, high, missing); }
            continue;
        }
        if rule.template.len == 0 {
            if missing == 0 { empty = true; }
            else { partial = true; }
            continue;
        }
        if links {
            if find(rule.modifiers, "custom_") >= 0 { return "custom_rule"; }
            let line, ok = game::render_stat(rule.template, rule.modifiers, low, high, true, missing);
            if !ok || line.len == 0 { return "unchecked"; }
            let marker = find(line, ">{{");
            let styled = starts_with(line, "<") && marker > 1 && ends_with(line, "}}") && marker + 5 < line.len;
            let expected = links.keywords(if styled { line[marker + 3..line.len - 2] } else { line[..] }, false);
            if !has_description_line(text, expected) {
                if details { details.clear(); details.append(expected); }
                return "line_not_found";
            }
            checked = true;
            continue;
        }
        if missing == 0 { return "matching_rule"; }
        partial = true;
    }
    if checked { return "matching_rule"; }
    if empty { return "empty_template"; }
    return if partial { "partial_inputs" } else { "unmatched_conditions" };
}

fn buff_linked(mods: game::Table&, buffs: game::Table&, row: i64, stat: i64) -> bool {
    let first = mods.cells(row, mods.column("BuffTemplate"));
    let others, valid = mods.list(row, mods.column("BuffTemplate2"));
    if !valid { abort("invalid modifier buff list"); }
    for i in others.count + 1 {
        if i == 0 && first.missing(0) { continue; }
        let owner = if i == 0 { first.integer(0) } else { others.integer(i - 1) };
        let stats, ok = buffs.list(owner, buffs.column("Stats"));
        if !ok { abort("invalid buff stats"); }
        for j in stats.count { if stats.integer(j) == stat { return true; } }
    }
    return false;
}

struct LevelProperty { level: i64, key: const u8[:], value: const u8[:] }

// Read archived compact exports and current numbered wiki arguments independently
// of the renderer. The ordinal is not necessarily the actual game level.
fn level_properties(f: DraftFields&, out: LevelProperty[>..]&) -> bool {
    let levels = f.values.get("gem_levels");
    if levels {
        for line, j in split(levels, '\n') {
            let parts = split(line, ';'); if parts.len != 3 { return false; }
            let key = trim(parts[1]); let value = trim(parts[2]);
            if j == 0 {
                if trim(parts[0]) != "level" || key != "field" || value != "value" { return false; }
                continue;
            }
            let level, valid = parse_int(trim(parts[0])); if !valid || level < 1 || level > 2147483647 { return false; }
            out.push(LevelProperty { level, key, value });
        }
        return true;
    }
    for name in f.names {
        if !starts_with(name, "level") { continue; }
        let prefix, key, has = split_once(name, '_');
        if !has || starts_with(key, "stat") { continue; }
        let raw = f.values.get(prefix); guard raw else { return false; }
        let level, valid = parse_int(raw); if !valid || level < 1 || level > 2147483647 { return false; }
        let value = f.values.get(name); guard value else { return false; }
        out.push(LevelProperty { level, key, value });
    }
    return true;
}

fn has_description_line(text: u8[:], raw: u8[:]) -> bool {
    // The wiki keeps the visible rune label but not the client icon.
    let icon, label, closed = split_once(raw, ">> ");
    let expected = if closed && starts_with(icon, "<<ExpedRune") && !contains(icon, ' ') { label } else { raw };
    if find(str("<br>", text, "<br>"), str("<br>", expected, "<br>")) >= 0 { return true; }
    for line in split(text, "<br>") {
        if starts_with(line, "<span class=\"tooltip\" title=\"") && ends_with(line, str("\">", expected, "</span>")) { return true; }
        var plain: u8[>..] = []; format_replaced(plain, line, "{{!}}", "|");
        if plain == expected { return true; }
    }
    return false;
}
