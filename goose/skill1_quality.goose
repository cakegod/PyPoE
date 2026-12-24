import std;
import game from "./game";

// A quality row selects prose at two sample qualities. Prefer the sample
// exposing more numeric slots across all its translations, not the longer text.
fn skill1_slots(text: u8[:]) -> i64 {
    var count = 0; var at = 0;
    while at < text.len {
        let c = text[at]; at++; if c != '{' { continue; }
        var end = at; while end < text.len && text[end] != '{' && text[end] != '}' { end++; }
        if end == text.len || text[end] != '}' { continue; }
        var i = at; while i < end && text[i] >= '0' && text[i] <= '9' { i++; }
        let spec = text[i..end];
        if spec.len > 0 && spec[0] != ':' && !(any(["d", "%", "+", "-", "+d", "-d", "+%", "-%"]) { it == spec }) { continue; }
        count++; at = end + 1;
    }
    return count;
}

fn skill1_quality_row(book: game::Descriptions&, file: i64, row: game::Stat[:], lines: u8[>..]&, err: u8[>..]&) -> bool {
    if row.len == 0 { return true; }
    var divisor = 1000; var hits: i64[>..] = [];
    for stat in row {
        divisor = min(divisor, abs(stat.high));
        if stat.high == 0 { continue; }
        var found: i64[>..] = [];
        book.lookup_groups(file, game::stat_alias(stat.id), false, found);
        for group in found { if !contains(hits, group) { hits.push(group); } }
    }
    divisor = max(50, divisor);
    var first: game::StatRule[>..] = []; var forty: game::StatRule[>..] = [];
    var a = 0; var b = 0;
    var starts: i64[>..] = []; var raw: i64[>..] = [];
    for n in hits {
        let g .= book.groups[n]; starts.clear(); raw.clear();
        let bp, missing = game::select_rule(g, row, false, starts, raw, ~(0 as u64), divisor);
        starts.clear(); raw.clear();
        let q40, absent = game::select_rule(g, row, false, starts, raw, ~(0 as u64), 25);
        first.push(bp); forty.push(q40); a += skill1_slots(bp.template); b += skill1_slots(q40.template);
    }
    for n, i in hits {
        let rule = if b >= a { forty[i] } else { first[i] }; if rule.bounds.len == 0 { continue; }
        starts.clear(); raw.clear(); var mask: u64 = 0;
        for id, slot in book.groups[n].ids {
            var value = 0;
            for stat in row { if stat.id == id { value = stat.high; mask |= (1 as u64) << slot; break; } }
            starts.push(0); raw.push(value);
        }
        // A PoE 1 quality progression retains precise fractional endpoints,
        // even when a client scalar uses a fixed decimal quantifier.
        var modifiers = str("");
        for token in words(rule.modifiers) {
            if modifiers.len > 0 { modifiers.push(' '); }
            if ends_with(token, "_1dp") || ends_with(token, "_2dp") { modifiers.append(token[..token.len - 4]); }
            else { modifiers.append(token); }
        }
        let text, ok = game::render_stat(rule.template, modifiers, starts[..], raw[..], false, 0, true, [], mask, true);
        if !ok { format(err, "Unsupported quality translation for ", book.groups[n].ids[0], " (", rule.modifiers, ")."); return false; }
        append_stat(lines, text);
    }
    return true;
}

fn skill1_quality<Put>(book: game::Descriptions&, file: i64, links: game::Links&, table: game::Table&, idx: game::RowLinks&, stat_names: const u8[:][:], effect: i64, err: u8[>..]&) -> bool {
    var lines = str(""); var stats: game::Stat[>..] = []; var breaks: f64[>..] = [];
    var row: game::Stat[>..] = []; let keys = table.column("StatsKeys"); let amounts = table.column("StatsValuesPermille");
    idx.rows(effect) { i =>
        if err.len == 0 {
            let ids, ok = table.list(i, keys); let v, read = table.list(i, amounts);
            if !ok || !read || ids.count != v.count { format(err, "Effect ", effect, ": quality StatsKeys and StatsValuesPermille length mismatch"); }
            else {
                row.clear();
                for j in v.count {
                    let k = ids.integer(j);
                    if ids.missing(j) || k < 0 || k >= stat_names.len || stat_names[k].len == 0 || v.missing(j) { format(err, "Effect ", effect, ": invalid quality stat at slot ", j); break; }
                    let id = stat_names[k]; let value = v.integer(j); let amount = abs(value);
                    let stat = game::Stat { id, 0, value }; row.push(stat);
                    var seen = false;
                    for prev in stats { if prev.id == id { seen = true; if value != prev.high { format(err, "Effect ", effect, ": conflicting quality Stats for ", id); } break; } }
                    if err.len > 0 { break; }
                    if !seen { stats.push(stat); }
                    if amount > 0 && amount < 1000 {
                        let at = 1000.0 / amount; if !contains(breaks, at) { breaks.push(at); }
                    }
                }
                if err.len == 0 { skill1_quality_row(book, file, row[..], lines, err); }
            }
        }
    };
    if err.len > 0 { return false; }
    if lines.len > 0 {
        var clean = str(""); format_replaced(clean, lines, "\r", "");
        Put("quality_type1_stat_text", links.keywords(clean, true));
    }
    sort(breaks) { a, b => a < b };
    if breaks.len > 0 {
        var text = str(""); for at, i in breaks { if i > 0 { text.push(','); } format(text, at); }
        Put("quality_type1_breakpoints", text);
    }
    for stat, i in stats {
        Put(str("quality_type1_stat", i + 1, "_id"), stat.id);
        Put(str("quality_type1_stat", i + 1, "_value"), str(stat.high));
    }
    return true;
}
