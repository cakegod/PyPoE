import std;
import binary;
import os;
import game from "../game";
import testing;

fn inherited_rules<T>(t: T&) {
    var book = game::Descriptions {};
    let count = "description\n1 count\n1\n# \"Count {0}\"\nlang \"French\"\n1\n# \"Quantité {0}\"\n";
    let indexed = book.index_text("root", str(count, "description\n2 a b\n1\n# # \"Both {0}/{1}\""), "English") &&
       book.index_text("same", str("include \"root\"\nno_description a\n no_description count\n", count), "English") &&
       book.index_text("changed", "include \"same\"\ndescription\n1 count\n1\n# \"Count {0}\"\nlang \"French\"\n1\n# \"Nombre {0}\"", "English");
    if !indexed { t.check(false, "overrides"); }
    var hits: i64[>..] = [];
    book.lookup_groups(1, "count", false, hits);
    if hits.len != 1 || hits[0] != 0 { t.check(false, "identical localization changed position"); }
    hits.clear();
    book.lookup_groups(2, "count", false, hits);
    if hits.len != 1 || hits[0] != 3 { t.check(false, "changed localization kept old position"); }
    hits.clear();
    if book.lookup_groups(1, "b", false, hits) || hits.len != 0 || !book.suppresses(1, "a") { t.check(false, "compound suppression"); }
    book.lookup_groups(0, "b", false, hits);
    if hits.len != 1 { t.check(false, "modified parent"); }
}

fn compiled_bounds<T>(t: T&) {
    let source = "description\n2 a b\n4\n# # \"first wildcard\"\n#|# # \"later wildcard\"\n!1|2 #|0 \"negated\"\n1|99# 0 \"bounded\"\nlang \"French\"\n4\n# # \"premier\"\n#|# # \"autre\"\n!1|2 #|0 \"négation\"\n1|99# 0 \"borné\"";
    var book = game::Descriptions {};
    if !book.index_text("limits", source, "French") { t.check(false, "compiled ranges"); }
    fn check(a: i64, b: i64, mask: u64, expected: u8[:]) {
        var low: i64[>..] = []; var high: i64[>..] = [];
        let rule, missing = game::select_rule(book.groups[0], [game::Stat { "a", a, a }, game::Stat { "b", b, b }], false, low, high, mask);
        if rule.template != expected || missing != 0 { t.check(false, expected); }
    }
    check(1, 3, 0, "premier");
    check(-9223372036854775808, -1, 0, "négation");
    check(9223372036854775807, 0, 0, "négation");
    check(25, 0, 1, "négation"); // Quality operand is 0.5, not 0 or 25.
    check(50, 0, 1, "borné");
}

fn indexed<T>(t: T&) {
    var book = game::Descriptions {};
    let base = "description\n2 low high\n1\n# # \"Range {0} to {1}\"\ndescription\n1 count\n6\n# \"Fallback {0}\"\n5 \"Exact {0}\"\n5 \"Later exact {0}\"\n# gem_quality \"Quality fallback {0}\"\n7 gem_quality \"Exact quality {0}\"\n7 gem_quality \"Later exact quality {0}\"\ndescription\n1 obsolete\n1\n# \"Old\"";
    let child = "include \"base.csd\"\nno_description obsolete\ndescription\n1 count\n1\n# gem_quality \"New {0}\"";
    if !book.index_text("base.csd", base, "French") || !book.index_text("skill.csd", child, "English") { t.check(false, "descriptions"); }
    fn check(file: i64, id: u8[:], n: i64, quality: bool, expected: u8[:]) {
        let stat = game::Stat { id, n, n };
        var hits: i64[>..] = [];
        book.match_groups(file, [stat], quality, hits);
        if hits.len != 1 { t.check(false, "group count"); }
        let group = book.groups[hits[0]];
        var low: i64[>..] = []; var high: i64[>..] = [];
        let rule, missing = game::select_rule(group, [stat], quality, low, high);
        let result, valid = game::render_stat(rule.template, rule.modifiers, low, high);
        if !valid || result != expected || (missing != 0) != (id == "high") { t.check(false, str(expected, " got ", result)); }
    }
    check(0, "count", 5, false, "Exact 5");
    check(0, "count", 9, false, "Fallback 9");
    check(0, "count", 5, true, "Quality fallback 5");
    check(0, "count", 7, true, "Exact quality 7");
    check(1, "count", 5, false, "Exact 5");
    check(1, "count", 5, true, "New 5");
    check(1, "high", 7, false, "Range 0 to 7");
    if !book.suppresses(1, "obsolete") || book.suppresses(0, "obsolete") { t.check(false, "no_description"); }
    var skill = game::Descriptions {};
    let block_text = "no_identifiers\n\ndescription\n1 radius\n2\n# table_only \"Radius@{0}\"\n# \"Radius is {0} metres\"\n";
    if !skill.index_text("active", block_text, "English") { t.check(false, "skill dictionary"); }
    var small: i64[>..] = []; var large: i64[>..] = [];
    let line, missing = game::select_rule(skill.groups[0], [game::Stat { "radius", 1, 2 }], false, small, large);
    if line.template != "Radius is {0} metres" { t.check(false, "table-only format leaked into skill"); }
    let inherited = "description\r\n1 action_speed_-%\r\n1\r\n# \"Speed {0}\"\r\n";
    let suppress = "include \"root.csd\"\r\nno_description action_speed_-%\r\nno_description map_summon_exploding_buff_storms\r\ndescription\r\n1 life\r\n1\r\n# \"Life {0}\"\r\n";
    if !book.index_text("root.csd", inherited, "English") || !book.index_text("child.csd", suppress, "English") { t.check(false, "CRLF"); }
    if !book.suppresses(3, "action_speed_-%") || !book.suppresses(3, "map_summon_exploding_buff_storms") { t.check(false, "inherited suppression"); }
    var received: i64[>..] = [];
    book.match_groups(3, [game::Stat { "action_speed_-%", 1, 1 }, game::Stat { "life", 2, 2 }], false, received);
    if received.len != 1 || book.groups[received[0]].ids[0] != "life" { t.check(false, "suppressed group"); }
    check(2, "action_speed_-%", 1, false, "Speed 1");
    check(3, "life", 2, false, "Life 2");
    let compound = "description\n2 a b\n1\n# # \"Both {0}/{1}\"\ndescription\n1 solo\n1\n# \"Single {0}\"\ndescription\n2 b a\n1\n# # \"Reversed {0}/{1}\"";
    if !book.index_text("groups", compound, "English") { t.check(false, "compound groups"); }
    let input = [game::Stat { "solo", 4, 4 }, game::Stat { "b", 6, 6 }, game::Stat { "a", 8, 8 }, game::Stat { "a", 9, 9 }];
    received.clear(); book.match_groups(4, input, false, received);
    if received.len != 3 { t.check(false, "duplicate compound"); }
    for hit, i in received {
        if hit != [1, 0, 2][i] + book.groups.len - 3 { t.check(false, "group order"); }
        var lo: i64[>..] = []; var hi: i64[>..] = [];
        let rule, mask = game::select_rule(book.groups[hit], input, false, lo, hi);
        let text, rendered = game::render_stat(rule.template, rule.modifiers, lo, hi);
        if !rendered || mask != 0 || text != ["Single 4", "Both 9/6", "Reversed 6/9"][i] { t.check(false, "compound translation"); }
    }
    if !book.index_text("alias", "description\n1 virtual_plague_bearer_maximum_stored_poison_damage\n1\n# \"Damage {0}\"", "English") { t.check(false, "alias"); }
    check(5, "corrosive_shroud_maximum_stored_poison_damage", 25, false, "Damage 25");
    book.custom = book.files.len;
    if !book.index_text("custom", "description\n1 count\n1\n# \"Custom {0}\"", "English") { t.check(false, "custom"); }
    check(0, "count", 5, false, "Custom 5");
    if !book.index_text("restored", "no_description count\ndescription\n1 count\n1\n# \"Here {0}\"", "English") { t.check(false, "replacement"); }
    check(7, "count", 1, false, "Here 1");
    if book.index_text("broken", "description\n1 invalid\n1\n# \"unclosed", "English") { t.check(false, "invalid description"); }
}

// Deliberately put the decoding boundary inside a long localized rule.
fn chunked_descriptions<T>(t: T&) {
    var text = str("include \"root\"\r\ndescription\r\n1 count\r\n1\r\n# \"Count {0}\"\r\nlang \"French\"\r\n1\r\n# \"Quantité ");
    text.push_n('a', 132000);
    text.append(" 🧊 {0}\"\r\nno_description obsolete\r\ndescription second\n1 speed\n1\n# \"Speed {0}\"\nlang \"French\"\n1\n# \"Vitesse {0}\"");
    var raw: u8[>..] = [255, 254];
    each_utf8(text) { cp =>
        if cp <= 0xffff { binary::write_u16le(raw, cp as u16); }
        else {
            binary::write_u16le(raw, (0xd800 + ((cp - 0x10000) >> 10)) as u16);
            binary::write_u16le(raw, (0xdc00 + (cp & 1023)) as u16);
        }
    };
    for start in [0, 2] {
        var book = game::Descriptions {};
        if !book.index_text("root", text, "French") || !book.index_utf16("child", raw[start..], "French") { t.check(false, "chunked descriptions"); }
        if book.files.len != 2 || book.files[1].first != 2 || book.files[1].stop != 4 ||
           book.files[1].includes.len != 1 || book.files[1].includes[0] != "root" || !book.suppresses(1, "obsolete") { t.check(false, "description file boundaries"); }
        for i in 2 {
            if book.groups[i].signature != book.groups[2 + i].signature || book.groups[i].rules[0].template != book.groups[2 + i].rules[0].template {
                t.check(false, "localized template or signature changed at boundary");
            }
        }
        if book.groups[3].rules[0].template != "Vitesse {0}" { t.check(false, "lost last group"); }
    }
    for tail in ["x", "\x00\x00", "\x00\xd8", "\x00\xdc", "\x00\xd8x\x00"] {
        var broken = game::Descriptions {};
        if broken.index_utf16("invalid", str(raw, tail), "English") || broken.source("invalid") >= 0 { t.check(false, "invalid UTF-16 accepted"); }
    }
}
