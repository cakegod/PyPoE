import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_editor_statements(t: Test&) {
    let body = "\n'''Old Rounds''' is a [[skill]] which requires a [[crossbow]].\nThis skill cannot be supported by {{il|Speed}}.\nRounds deals 145% of Attack Damage at gem level 20.\nRounds has a 1.25 second cooldown.\n==Recommended support gems==\n{{Recommended support gems\n|t1_1 = {{il|Damage I|Damage}}\n}}\n==Version history==\n{{Version history table row|1.0.1|\nRounds has a 99 second cooldown.\n}}";
    var rows = str("");
    profiling::editor_statements(body, 3, "Rounds", 22, "Metadata/X#Y", "", "Rounds", "1.0.1.1", rows);
    for key in ["\t5\tLead\tOld Rounds\tRounds\t", "\tWeapon\tCrossbow\t", "\tCannot support\tSpeed\t", "\tDamage\t145\t20\t", "\tCooldown\t1250\t", "\tRecommended\tDamage I\tt1_1\t", "\tRevision\tRounds\t1.0.1\t"] { t.truth(find(rows, key) >= 0); }
    t.truth(find(rows, "99 second") < 0);
}
fn test_skip_examples(t: Test&) {
    let body = "<!--\n'''Other''' is a skill.\n-->\n<nowiki>\nX can be supported by A.\n</nowiki>\n{{Other\n|t1_1 = {{il|A}}\n}}\nIf X can be supported by A.\nA minion has a 4 second cooldown.\nX can be supported by [[B]] if triggered.\nX has a 0.0001 second cooldown.\n==Version history==\n{{Version history table row|1.0.10|";
    var rows = str("");
    profiling::editor_statements(body, 0, "X", 2, "Metadata/X#X", "Historical", "X", "1.0.1.1", rows);
    t.equal(rows[..], "X\t2\tMetadata/X#X\tHistorical\t0\tRevision\tX\t\t\n");
}

fn test_context_gates(t: Test&) {
    let rows = "Gem:T\tprimary\tSkill:T\nGem:T\tadditional effect\tSkill:Blast\nSkill:T\tActiveSkillTypes 1\tMechanic:ThrowsTrap\nSkill:T\tMinionActiveSkillTypes 1\tMechanic:Hit\nSkill:Blast\tActiveSkillTypes 1\tMechanic:Hit\nSkill:Blast\tActiveSkillTypes 2\tMechanic:Triggered\nSkill:Blast\tWieldableClasses\tWeaponClass:Bow\nSkill:Blast\tWieldableClasses\tWeaponClass:Crossbow\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:Hit\nGem:B\tprimary\tSkill:B\nSkill:B\tIsSupport\t=true\nSkill:B\tAllowedActiveSkillTypes 1\tMechanic:Hit\nSkill:B\tExcludedActiveSkillTypes 1\tMechanic:Triggered\nSkill:B\tIgnoreMinionTypes\t=true\n";
    var g = profiling::Graph {}; var s = profiling::Snapshot { g }; t.truth(s.load_facts(rows));
    var ctx = profiling::SupportContexts {}; ctx.index_contexts(s);
    t.equal(ctx.codes[..], "NNPIPX");
    let extra = "Skill:A\tSupportWeaponRestrictions\tWeaponClass:Bow\nSkill:A\tSupportsGemsOnly\t=true\n";
    let data = str(rows, extra); var h = profiling::Graph {}; var b = profiling::Snapshot { h }; t.truth(b.load_facts(data));
    var c = profiling::SupportContexts {}; c.index_contexts(b);
    let active = b.intern("Skill:Blast"); let sup = b.intern("Skill:A");
    t.equal(c.predict(b, active, sup, false, "item", "Bow", "off", -1), 'G');
    t.equal(c.predict(b, active, sup, false, "gem", "Bow", "off", -1), 'P');
    t.equal(c.predict(b, active, sup, false, "gem", "Crossbow", "off", -1), 'D');
    t.equal(c.predict(b, active, sup, false, "gem", "", "off", -1), 'W');
    t.equal(c.predict(b, active, sup, false, "gem", "Spear", "off", -1), '?');
}
fn test_linked_context(t: Test&) {
    let rows = "Gem:S\tprimary\tSkill:S\nSkill:S\tActiveSkillTypes 1\tMechanic:Spell\nSkill:S\tAddTypes 1\tMechanic:Fire\nSkill:S\tMinionActiveSkillTypes 1\tMechanic:Hit\nSkill:S\tAddMinionTypes 1\tMechanic:Fire\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:Fire\nSkill:A\tExcludedActiveSkillTypes 1\tMechanic:Triggered\nGem:B\tprimary\tSkill:B\nSkill:B\tIsSupport\t=true\nSkill:B\tAllowedActiveSkillTypes 1\tMechanic:Spell\nSkill:B\tAddedActiveSkillTypes 1\tMechanic:Triggered\nSkill:B\tAddedMinionActiveSkillTypes 1\tMechanic:Fire\n";
    var g = profiling::Graph {}; var s = profiling::Snapshot { g }; t.truth(s.load_facts(rows));
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    let skill = s.intern("Skill:S"); let a = s.intern("Skill:A"); let b = s.intern("Skill:B");
    fn code(q: u8[:], linked: i32, minion: bool = false) -> u8 { return c.predict(s, skill, a, minion, "gem", "", q, linked); }
    t.equal(code("", -1), 'Q'); t.equal(code("off", -1), 'N'); t.equal(code("on", -1), 'P');
    t.equal(code("on", b), 'X'); t.equal(code("on", -1), 'P');
    t.equal(code("off", b, true), 'P'); t.equal(code("off", -1, true), 'N');
    t.equal(code("on", a), '?');
}

fn test_gameplay_evidence(t: Test&) {
    let rows = "Gem:S\tprimary\tSkill:S\nSkill:S\tActiveSkillTypes 1\tMechanic:Hit\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:Hit\n";
    var g = profiling::Graph {}; var s = profiling::Snapshot { g }; t.truth(s.load_facts(rows));
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    let header = profiling::observation_header();
    let valid = str(header, "1.0\tSkill:S\tSkill:A\teffect\tgem\t\toff\t\tfail\tlocal test 1\n");
    var out = str(""); t.truth(c.observations(s, "1.0", valid, out)); t.truth(find(out, "\tP\tReview\n") >= 0);
    t.truth(!c.observations(s, "1.0.1", valid, out));
    for suffix in ["1.0\tSkill:S\tSkill:A\teffect\tgem\t\t\t\tpass\t", "1.0\tSkill:S\tSkill:A\teffect\tgem\t\t\t\tmaybe\tdata", "wrong columns"] {
        t.truth(!c.observations(s, "1.0", str(header, suffix), out));
    }
    var plan = str(""); profiling::playtest_plan("1.0", "active\tsupport\tprevious\tcurrent\nSkill:S\tSkill:A\tN\tP\n", plan);
    var empty = str(""); t.truth(c.observations(s, "1.0", plan, empty)); t.truth(find(empty, "Skill:S") < 0);
}
