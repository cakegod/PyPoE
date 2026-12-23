import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn check_text<T>(t: T&, actual: u8[:], wanted: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, wanted, file, line);
}

fn test_rendered_fields(t: Test&) {
    var page = SkillPage {};
    page.field("name", "Rune");
    page.field("gem_description", "A | B");
    page.field("skill_section1_text", "  Fire  \n  Cold");
    page.field("quality_type1_stat_text", "Bonus<br>Second");
    page.progression.count = 2;
    page.progression.rows.push(GemRow { "gem_levels", 2, 0, "level_requirement", "9" });
    page.progression.rows.push(GemRow { "gem_stats", 0, 1, "fire_damage", "7" });
    page.progression.rows.push(GemRow { "gem_level_text", 1, 0, "text", "Burn | freeze" });
    if !page.pack() { t.fail(page.error); }
    let text = gem_format_fields(page.fields);
    var audit = GemAudit {};
    var fields: GemField[>..] = [];
    var bytes:  u8[>..]       = [];
    if !audit.rendered(page, text, fields, bytes) || audit.failed { t.fail(page.error); }
    check_text(t, gem_value(fields, "gem_description"), "A | B");
    check_text(t, gem_value(fields, "skill_section1_text"), "Fire\nCold");
    check_text(t, gem_value(fields, "quality_type1_stat_text"), "Bonus<br>Second");
    check_text(t, gem_value(fields, "gem_stats[0].fire_damage"), "7");
    check_text(t, gem_value(fields, "gem_levels[1]"), "True");
    check_text(t, gem_value(fields, "gem_levels[2].level_requirement"), "9");
    check_text(t, gem_value(fields, "gem_level_text[1]"), "Burn | freeze");
    var broken: u8[>..] = [];
    format_replaced(broken, text, "fire_damage", "cold_damage");
    if !audit.rendered(page, broken, fields, bytes) || !audit.failed { t.fail("missing round trip error"); }
    t.equal(audit.items.len, 1);
    check_text(t, audit.items[0].check, "wikitext_round_trip");
}

fn test_internal_gems(t: Test&) {
    t.named("placeholder_effect") { check_text(t, internal_gem("DoLiterallyNothingPlayer", ""), "Placeholder effect"); };
    t.named("removed_skill") { check_text(t, internal_gem("UnusablePlayer", "[DNT]"), "Removed skill"); };
    t.named("playtest_attack") { check_text(t, internal_gem("PlaytestAttack", ""), "Playtest skill"); };
    t.named("playtest_slam") { check_text(t, internal_gem("PlaytestSlam", ""), "Playtest skill"); };
    t.named("playtest_spell") { check_text(t, internal_gem("PlaytestSpell", ""), "Playtest skill"); };
    t.named("disabled_description") { check_text(t, internal_gem("Other", "[DNT] Disabled"), "Primary description marked internal by the client"); };
    t.named("unused_description") { check_text(t, internal_gem("Other", "[UNUSED] Secret"), "Primary description marked internal by the client"); };
    t.named("normal_marker") { check_text(t, internal_gem("Other", "Normal [DNT]"), ""); };
}

fn test_placeholders_and_sections(t: Test&) {
    t.equal(gem_placeholder("Summon {12}"), true);
    t.equal(gem_placeholder("Summon {}"), false);
    t.equal(gem_placeholder("Summon {type}"), false);
    t.equal(section_contains("Power 10", "Power 1"), false);
    t.equal(section_contains("First\nPower 1\nLast", "Power 1"), true);
}

fn test_repeated_sections(t: Test&) {
    let sections = [SectionBlock { "hit", "Fire\nDamage" }, SectionBlock { "blast", "Cold\nDamage" }];
    let sources = [SectionSource { 0, "Fire\nDamage" }, SectionSource { 1, "Cold\nDamage" }];
    var overlap = GemAudit {};
    overlap.check_repeated(sections, sources);
    check_text(t, overlap.reasons, "");
    overlap.check_repeated(sections, sources[..1]);
    check_text(t, overlap.reasons, "Repeated lines across sections");
}

fn test_axes(t: Test&) {
    var levels = GemLevels {};
    let _ = levels.primary.put(1, 0);
    let _ = levels.primary.put(2, 1);
    let _ = levels.primary.put(4, 2);
    let _ = levels.primary.put(21, 3);
    let _ = levels.timing.put(1, 0);
    let _ = levels.timing.put(3, 1);
    levels.count = levels.primary.consecutive();
    levels.visible = levels.count;
    var audit = GemAudit {};
    audit.check_axes(levels, 2);
    check_text(t, audit.reasons, "Unprojected primary levels: 4; Missing playable requirements: 2; Missing playable effect rows: 2; Effect only playable rows: 3");
}
