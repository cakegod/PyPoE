import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn expect(actual: u8[:], wanted: u8[:]) {
    if actual != wanted { print("got: ", actual); abort(wanted); }
}

fn main() {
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
