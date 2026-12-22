import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn expect(actual: u8[:], wanted: u8[:]) {
    if actual != wanted { print("got: ", actual); abort(wanted); }
}

fn rendered_fields() {
    var page = SkillPage {};
    page.field("name", "Rune");
    page.field("gem_description", "A | B");
    page.field("skill_section1_text", "  Fire  \n  Cold");
    page.field("quality_type1_stat_text", "Bonus<br>Second");
    page.progression.count = 2;
    page.progression.rows.push(GemRow { "gem_levels", 2, 0, "level_requirement", "9" });
    page.progression.rows.push(GemRow { "gem_stats", 0, 1, "fire_damage", "7" });
    page.progression.rows.push(GemRow { "gem_level_text", 1, 0, "text", "Burn | freeze" });
    if !page.pack() { abort(page.error); }
    let text = gem_format_fields(page.fields);
    var audit = GemAudit {};
    var fields: GemField[>..] = [];
    var bytes:  u8[>..]       = [];
    if !audit.rendered(page, text, fields, bytes) || audit.failed { abort(page.error); }
    expect(gem_value(fields, "gem_description"), "A | B");
    expect(gem_value(fields, "skill_section1_text"), "Fire\nCold");
    expect(gem_value(fields, "quality_type1_stat_text"), "Bonus<br>Second");
    expect(gem_value(fields, "gem_stats[0].fire_damage"), "7");
    expect(gem_value(fields, "gem_levels[1]"), "True");
    expect(gem_value(fields, "gem_levels[2].level_requirement"), "9");
    expect(gem_value(fields, "gem_level_text[1]"), "Burn | freeze");
    var broken: u8[>..] = [];
    format_replaced(broken, text, "fire_damage", "cold_damage");
    if !audit.rendered(page, broken, fields, bytes) || !audit.failed { abort("missing round trip error"); }
    expect(audit.items[0].check, "wikitext_round_trip");
}

fn main() {
    rendered_fields();
    expect(internal_gem("DoLiterallyNothingPlayer", ""), "Placeholder effect");
    expect(internal_gem("UnusablePlayer", "[DNT]"), "Removed skill");
    expect(internal_gem("PlaytestAttack", ""), "Playtest skill");
    expect(internal_gem("PlaytestSlam", ""), "Playtest skill");
    expect(internal_gem("PlaytestSpell", ""), "Playtest skill");
    for desc in ["[DNT] Disabled", "[UNUSED] Secret"] {
        expect(internal_gem("Other", desc), "Primary description marked internal by the client");
    }
    expect(internal_gem("Other", "Normal [DNT]"), "");
    if !gem_placeholder("Summon {12}") || gem_placeholder("Summon {}") || gem_placeholder("Summon {type}") { abort("placeholder"); }
    if section_contains("Power 10", "Power 1") || !section_contains("First\nPower 1\nLast", "Power 1") { abort("whole lines"); }
    let sections = [SectionBlock { "hit", "Fire\nDamage" }, SectionBlock { "blast", "Cold\nDamage" }];
    let sources = [SectionSource { 0, "Fire\nDamage" }, SectionSource { 1, "Cold\nDamage" }];
    var overlap = GemAudit {};
    overlap.check_repeated(sections, sources);
    expect(overlap.reasons, "");
    overlap.check_repeated(sections, sources[..1]);
    expect(overlap.reasons, "Repeated lines across sections");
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
    expect(audit.reasons, "Unprojected primary levels: 4; Missing playable requirements: 2; Missing playable effect rows: 2; Effect only playable rows: 3");
}
