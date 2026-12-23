import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn test_gem_roundtrip_keys(t: Test&) {
    var normalized: u8[>..] = [];
    t.equal(normalized_gem_value(normalized, "name", "  Rune  "), "Rune");
    t.equal(normalized_gem_value(normalized, "description", "  A {{!}} B\n C  "), "A | B\n C");
    t.equal(normalized_gem_value(normalized, "skill_section1_text", " A  \n  B {{!}} C\n D  "), "A\nB | C\nD");
    t.equal(normalized_gem_value(normalized, "quality_type1_stat_text", "first<br>\r\n   second\n third "), "first<br>second\n third");

    var page = SkillPage {};
    page.field("expected", "");
    page.field("name", "Rune");
    if !page.pack() { t.fail(page.error); }
    let body = gem_format_fields(page.fields);
    var fields:  GemField[>..] = [];
    var bytes:   u8[>..]       = [];
    var changed: u8[>..]       = [];
    format_replaced(changed, body, "|expected =", "|unexpected =");
    var audit = GemAudit {};
    if !audit.rendered(page, changed, fields, bytes, false) || !audit.failed { t.fail("empty fields swapped without a finding"); }
    t.equal(audit.items.len, 1);
    t.equal(audit.items[0].check, "wikitext_round_trip");
    t.equal(audit.strings.len, 2);
    t.equal(audit.strings[0], "expected");
    t.equal(audit.strings[1], "unexpected");
    var duplicate: u8[>..] = [];
    format_replaced(duplicate, body, "|expected =", "|name =");
    var repeated = GemAudit {};
    t.equal(repeated.rendered(page, duplicate, fields, bytes), false);
    t.equal(page.error, "Invalid Item arguments");
}
