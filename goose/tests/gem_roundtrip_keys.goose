import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn main() {
    var normalized: u8[>..] = [];
    if normalized_gem_value(normalized, "name", "  Rune  ") != "Rune"
        || normalized_gem_value(normalized, "description", "  A {{!}} B\n C  ") != "A | B\n C"
        || normalized_gem_value(normalized, "skill_section1_text", " A  \n  B {{!}} C\n D  ") != "A\nB | C\nD"
        || normalized_gem_value(normalized, "quality_type1_stat_text", "first<br>\r\n   second\n third ") != "first<br>second\n third" { abort("inline and multiline game text normalization"); }

    var page = SkillPage {};
    page.field("expected", "");
    page.field("name", "Rune");
    if !page.pack() { abort(page.error); }
    let body = gem_format_fields(page.fields);
    var fields:  GemField[>..] = [];
    var bytes:   u8[>..]       = [];
    var changed: u8[>..]       = [];
    format_replaced(changed, body, "|expected =", "|unexpected =");
    var audit = GemAudit {};
    if !audit.rendered(page, changed, fields, bytes, false) || !audit.failed || audit.items.len != 1 || audit.items[0].check != "wikitext_round_trip" { abort("empty fields swapped without a finding"); }
    if audit.strings.len != 2 || audit.strings[0] != "expected" || audit.strings[1] != "unexpected" { abort("missing or unexpected field names not reported"); }
    var duplicate: u8[>..] = [];
    format_replaced(duplicate, body, "|expected =", "|name =");
    var repeated = GemAudit {};
    if repeated.rendered(page, duplicate, fields, bytes) || page.error != "Invalid Item arguments" { abort("duplicate rendered field accepted"); }
}
