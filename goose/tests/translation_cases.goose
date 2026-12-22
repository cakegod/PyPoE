import std;
import os;
import game from "../game";
fn vectors() {
    var book = game::Descriptions {};
    let source = embed_file("../../tests/unit/game/formats/fixtures/Metadata/StatDescriptions/descriptions_base.txt");
    let extended = embed_file("../../tests/unit/game/formats/fixtures/Metadata/StatDescriptions/descriptions_extended.txt");
    if !book.index_utf16("Metadata/StatDescriptions/descriptions_base.txt", source, "English") || !book.index_utf16("extended", extended, "English") { abort(book.error); }
    if book.files[1].includes.len != 1 || book.source(book.files[1].includes[0]) != 0 { abort("missing parent"); }
    var count = 0;
    for line in split(embed_file("../../.cache/goose/translations.tsv"), '\n') {
        if line.len == 0 { continue; }
        let fields = split(line, '\t');
        let tokens = words(fields[0]);
        var stats: game::Stat[>..] = [];
        for i in tokens.len / 3 {
            let lo, ok = parse_int(tokens[3 * i + 1]);
            let hi, valid = parse_int(tokens[3 * i + 2]);
            if !ok || !valid { abort(line); }
            stats.push(game::Stat { tokens[3 * i], lo, hi });
        }
        for file in 2 {
            var hits: i64[>..] = [];
            book.match_groups(file, stats, false, hits);
            var result: u8[>..] = [];
            for hit in hits {
                var low: i64[>..] = []; var high: i64[>..] = [];
                let rule, mask = game::select_rule(book.groups[hit], stats, false, low, high);
                if mask != 0 { abort(line); }
                if rule.bounds.len == 0 { continue; }
                if stats[0].id == "test_multiple_values" && rule.template != "Multiple: {0} {1} {0} {1}" { abort(line); }
                var labels: game::StatLabel[>..] = [];
                if fields[1] != "numeric" {
                    let names = if fields[1] == "default" { "xyzA" } else { "2468" };
                    for i in low.len { labels.push(game::StatLabel { i, names[i..i + 1] }); }
                }
                let text, ok = game::render_stat(rule.template, rule.modifiers, low, high, false, mask, false, labels);
                if !ok { abort(line); }
                if result.len > 0 { result.push('|'); }
                result.append(text);
            }
            if result != fields[2] { abort(str(line, " saw ", result)); }
        }
        count++;
    }
    if count < 32 { abort("missing cases"); }
}
fn main() { markers(); vectors(); includes(); compounds(); }
fn includes() {
    for language, i in ["English", "German", "Italian", ""] {
        var book = game::Descriptions {};
        let base = "description\n1 damage\n1\n# \"Damage {0}\"\nlang \"French\"\n1\n# \"Dégâts {0}\"\nlang \"German\"\n1\n# \"Schaden {0}\"\ndescription\n1 obsolete\n1\n# \"Obsolete {0}\"\ndescription\n1 life\n1\n# \"Life {0}\"";
        if !book.index_text("base", base, language) || !book.index_text("specific", "include \"base\"", language) || !book.index_text("skill", "include \"base\"\nno_description obsolete\ndescription\n1 damage\n1\n# \"New damage {0}\"", language) || !book.index_text("nested", "include \"skill\"", language) || !book.index_text("early", "no_description obsolete\ninclude \"base\"", language) { abort(book.error); }
        let stats = [game::Stat { "damage", 10, 10 }, game::Stat { "life", 5, 5 }, game::Stat { "obsolete", 1, 1 }];
        for file in [1, 3, 2, 4, 0] {
            var hits: i64[>..] = [];
            book.match_groups(file, stats, false, hits);
            let changed = file == 2 || file == 3;
            if hits.len != (if file < 2 { 3 } else { 2 }) || book.suppresses(file, "obsolete") != (file >= 2) || hits[0] != (if changed { 3 } else { 0 }) || hits[1] != 2 { abort("override order"); }
            for hit, j in hits {
                var lo: i64[>..] = []; var hi: i64[>..] = [];
                let rule, missing = game::select_rule(book.groups[hit], stats, false, lo, hi);
                let actual, ok = game::render_stat(rule.template, rule.modifiers, lo, hi);
                let damage = if changed { "New damage 10" } else if i == 1 { "Schaden 10" } else { "Damage 10" };
                if !ok || missing != 0 || actual != [damage, "Life 5", "Obsolete 1"][j] { abort(actual); }
            }
        }
    }
}
fn compounds() {
    var book = game::Descriptions {};
    if !book.index_text("base", "description\n2 low high\n1\n# # \"Range {0} to {1}\"\ndescription\n1 radius\n1\n# \"Radius {0}\"", "English") || !book.index_text("child", "include \"base\"\ndescription\n1 radius\n1\n# gem_quality \"Extra {0}\"\ndescription\n1 charge\n2\n# \"Charges {0}\"\n# gem_quality \"More {0}\"", "English") { abort(book.error); }
    let input = [game::Stat { "high", 7, 7 }, game::Stat { "low", 0, 0 }];
    for size in [1, 2, 1] {
        var lo: i64[>..] = []; var hi: i64[>..] = [];
        let rule, missing = game::select_rule(book.groups[0], input[..size], false, lo, hi);
        let actual, ok = game::render_stat(rule.template, rule.modifiers, lo, hi);
        if !ok || actual != "Range 0 to 7" || missing != (2 - size) as u64 || lo[0] != 0 || lo[1] != 7 { abort("missing vs zero"); }
    }
    let stats = [game::Stat { "radius", 2, 2 }, game::Stat { "charge", 3, 3 }];
    for file in [1, 0, 1] {
        for quality in [true, false] {
            var hits: i64[>..] = [];
            book.match_groups(file, stats, quality, hits);
            if hits.len != file + 1 { abort("quality hits"); }
            for hit, j in hits {
                var lo: i64[>..] = []; var hi: i64[>..] = [];
                let rule, missing = game::select_rule(book.groups[hit], stats, quality, lo, hi);
                let actual, ok = game::render_stat(rule.template, rule.modifiers, lo, hi);
                if !ok || missing != 0 || actual != (if quality && file == 1 { ["Extra 2", "More 3"][j] } else { ["Radius 2", "Charges 3"][j] }) { abort(actual); }
            }
        }
    }
    for pos in [0, 2] {
        let text, ok = game::render_stat("{0}", str("negate ", pos), [5]);
        if ok { abort("invalid quantifier position"); }
    }
    if book.index_text("bad", "description\r\n\t1 strength\r\n\t1\r\n\t\tbroken\r\n", "English") || book.error != "strength" || book.source("bad") >= 0 { abort("stat diagnostic"); }
}
fn markers() {
    var book = game::Descriptions {};
    if !book.index_text("markers", "description\n1 first\n1\n# \"First {0}\" custom_hidden\ndescription\n1 second\n1\n# \"Second {0}\"", "English") || !book.index_text("skipped", "description\n1 first\n1\n1 \"Only one\"\ndescription\n1 second\n1\n# \"Other {0}\" custom_hidden", "English") { abort(book.error); }
    for file in 2 {
        let stats = [game::Stat { "first", file + 1, file + 1 }, game::Stat { "second", 2 + 2 * file, 2 + 2 * file }, game::Stat { "unknown", 9, 9 }];
        var hits: i64[>..] = [];
        book.match_groups(file, stats, false, hits);
        if hits.len != 2 || stats[2].id != "unknown" || stats[2].low != 9 { abort("missing input"); }
        for hit, i in hits {
            var lo: i64[>..] = []; var hi: i64[>..] = [];
            let rule, missing = game::select_rule(book.groups[hit], stats, false, lo, hi);
            if missing != 0 || lo.len != 1 || lo[0] != stats[i].low { abort("match inputs"); }
            if file == 1 && i == 0 { if rule.bounds.len != 0 { abort("skipped"); } continue; }
            let rendered, ok = game::render_stat(rule.template, rule.modifiers, lo, hi);
            let expected = if file == 0 { ["First 1", "Second 2"][i] } else { "Other 4" };
            if !ok || rendered != expected || (rule.modifiers == "custom_hidden") != (i == file) { abort(rendered); }
        }
    }
    if !book.index_text("compound", "description\n2 a b\n1\n# # \"Both {0}/{1}\"\ndescription\n1 solo\n1\n# \"Single {0}\"\ndescription\n2 b a\n1\n# # \"Reversed {0}/{1}\"", "English") { abort(book.error); }
    let input = [game::Stat { "solo", 4, 4 }, game::Stat { "b", 6, 6 }, game::Stat { "a", 8, 8 }, game::Stat { "a", 9, 9 }];
    var hits: i64[>..] = [];
    book.match_groups(2, input, false, hits);
    if hits.len != 3 { abort("compound deduplication"); }
    for hit, i in hits {
        var lo: i64[>..] = []; var hi: i64[>..] = [];
        let rule, missing = game::select_rule(book.groups[hit], input, false, lo, hi);
        let text, ok = game::render_stat(rule.template, rule.modifiers, lo, hi);
        if !ok || missing != 0 || hit != [5, 4, 6][i] || text != ["Single 4", "Both 9/6", "Reversed 6/9"][i] { abort(text); }
    }
    // Pending: run with the decimal-format argument to reproduce the Python 2.6 case.
    if args().len > 1 && args()[1] == "decimal-format" {
        var truncated = game::StatNumber { 2.6 };
        if !game::scale_stat(truncated, "divide_by_two_0dp") { abort("fixed precision"); }
        var result: u8[>..] = [];
        game::stat_number(result, truncated, 2.6);
        if result != "2" { abort(result); }
    }
    for amount, i in [3703701, 10, 5, 540] {
        let rule = ["divide_by_three 1", "divide_by_three 1", "divide_by_two_0dp 1", "degrees_per_second_to_degrees_2dp_if_required 1"][i];
        let text, ok = game::render_stat(if i == 3 { "Every {0} seconds" } else { "{0}" }, rule, [amount]);
        if !ok || text != ["1234567", "3.33333", "2", "Every 0.67 seconds"][i] { abort(str(rule, " got ", text)); }
    }
}
