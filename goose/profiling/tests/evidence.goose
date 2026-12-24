import game from "../../game";
import profiling from "..";
import testing from "../../../tools/vendor/goose-test/testing";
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
    for i in 3 { t.equal(profiling::code_row(ctx.codes, ctx.offsets, i, 2), "NNPIPX"[2 * i..2 * i + 2]); }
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

fn test_review_evidence(t: Test&) {
    let rows = "Gem:Metadata/T#T\tname\t=Throw\nGem:Metadata/T#T\tprimary\tSkill:T\nGem:Metadata/T#T\tadditional effect\tSkill:B\nSkill:T\tname\t=Throw\nSkill:T\tCooldown\t=1-20:1250\nSkill:T\tWieldableClasses\tWeaponClass:Bow\nSkill:T\tActiveSkillTypes 1\tMechanic:ThrowsTrap\nSkill:B\tname\t=Throw\nSkill:B\tprimary\tStatSet:B\nStatSet:B\tBaseMultiplier\t=20:4500\nSkill:B\tActiveSkillTypes 1\tMechanic:Attack\nSkill:B\tActiveSkillTypes 2\tMechanic:Hit\nGem:S\tprimary\tSkill:S\nGem:S\tname\t=Power\nSkill:S\tIsSupport\t=true\nSkill:S\tAllowedActiveSkillTypes 1\tMechanic:Hit\nArticle:Throw\tdraft\tGem:Metadata/T#T\n";
    var g = profiling::Graph {}; var s = profiling::Snapshot { g }; t.truth(s.load_facts(rows));
    let body = "'''Other''' is a skill which requires a [[crossbow]].\nThrow cannot be supported by [[Power]].\nThrow deals 145% of Attack Damage at gem level 20.\nThrow has a 1.5 second cooldown.\n{{Recommended support gems\n|t1_1 = {{il|Power}}\n|t2_1 = {{il|Power II}}\n}}";
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    for hold in ["", "Archived"] {
        let articles = str("article\trevision\tdraft\thold\nThrow\t88\tMetadata/T#T\t", hold, "\n");
        var prose = str(profiling::evidence_header()); profiling::editor_statements(body, 3, "Throw", 88, "Metadata/T#T", hold, "Throw", "1.0", prose);
        var checks = str("");
        t.truth(profiling::editor_checks(s, c, s, c, articles, prose, checks));
        if hold.len == 0 {
            for k in ["\tLead\tOther\tThrow\tReview\t", "\tWeapon\tCrossbow\t\tReview\t", "\tCannot support\tPower\t\tReview\t", "\tRecommended\tPower\tt1_1\tConsistent\t", "\tRecommended\tPower II\tt2_1\tUnresolved\t", "\tDamage\t145\t20\tConsistent\t", "\tCooldown\t1500\t\tReview\t", "additional effect Skill:B=P"] { t.truth(find(checks, k) >= 0); }
        } else { t.truth(find(checks, "\tReview\t") < 0 && find(checks, "\tHeld\t") >= 0); }
        t.truth(!profiling::editor_checks(s, c, s, c, "article\trevision\tdraft\thold\nThrow\t89\tMetadata/T#T\t\n", prose, checks));
    }
}

fn test_minion_comparison(t: Test&) {
    let rows = "Gem:T\tprimary\tSkill:T\nSkill:T\tActiveSkillTypes 1\tMechanic:CreatesMinion\nSkill:T\tMinionActiveSkillTypes 1\tMechanic:Strike\nGem:S\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\nSkill:S\tAllowedActiveSkillTypes 1\tMechanic:CreatesMinion\nSkill:S\tExcludedActiveSkillTypes 1\tMechanic:Immune\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:CreatesMinion\nSkill:A\tAllowedActiveSkillTypes 2\tMechanic:Strike\nSkill:A\tAllowedActiveSkillTypes 3\tMechanic:AND\nGem:B\tprimary\tSkill:B\nSkill:B\tActiveSkillTypes 1\tMechanic:Minion\n";
    let extra = str(rows, "Skill:T\tActiveSkillTypes 2\tMechanic:Immune\n");
    var g = profiling::Graph {}; var old = profiling::Snapshot { g }; t.truth(old.load_facts(rows));
    var h = profiling::Graph {}; var now = profiling::Snapshot { h }; t.truth(now.load_facts(extra));
    var a = profiling::SupportContexts {}; a.index_contexts(old); var b = profiling::SupportContexts {}; b.index_contexts(now);
    for i in 3 { t.equal(profiling::code_row(a.codes, a.offsets, i, 2), "PNNMMM"[2 * i..2 * i + 2]); t.equal(profiling::code_row(b.codes, b.offsets, i, 2), "XNNMMM"[2 * i..2 * i + 2]); }
    var changes = str(""); profiling::context_changes(old, a, now, b, changes);
    t.truth(find(changes, "Skill:T\tSkill:S\tP\tX\teffect\n") >= 0);
}
fn test_mechanic_signals(t: Test&) {
    let common = "Gem:Metadata/T#T\tprimary\tSkill:T\nSkill:T\tActiveSkillTypes 1\tMechanic:Hit\nSkill:T\tprimary\tStatSet:T\nSkill:T\tAltStats\tStat:chance\nGem:Metadata/T#T\tadditional effect\tSkill:X\nSkill:X\tActiveSkillTypes 1\tMechanic:Attack\nGem:S\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\nSkill:S\tAllowedActiveSkillTypes 1\tMechanic:Cold\n";
    let a = str(common, "StatSet:T\tConstantStats\tStat:chance\nSkill:X\tCooldown\t=1:0\n");
    let b = str(common, "StatSet:T\tFloatStats\tStat:spell_minimum_base_fire_damage\nStatSet:T\tConstantStatsValues movement_speed_+%_final_while_performing_action\t=-40\nSkill:X\tCooldown\t=1:25\n");
    var g = profiling::Graph {}; var old = profiling::Snapshot { g }; t.truth(old.load_facts(a));
    var h = profiling::Graph {}; var now = profiling::Snapshot { h }; t.truth(now.load_facts(b));
    var c = profiling::SupportContexts {}; c.index_contexts(now);
    var changes = str(""); var impact = str(""); old.differences(now, "removed", changes, impact); now.differences(old, "added", changes, impact);
    for suffix in ["\t\n", "1.0\t\n"] {
        let articles = str(profiling::evidence_header(), "T\t7\tMetadata/T#T\t\t0\tRevision\tT\t", suffix, "Old\t1\tMetadata/T#T\tHistorical\t0\tRevision\tT\t\t\n");
        var out = str(""); profiling::mechanic_checks(old, now, c, changes, articles, out);
        for rule in ["Movement penalty", "New damage", "No passing actor", "Quality dependency"] { t.truth(find(out, rule) >= 0); }
        t.truth(find(out, "\tOld\t") < 0); t.equal(find(out, "Secondary history") >= 0, suffix.len == 2);
    }
    let d = str(b, "Skill:T\tActiveSkillTypes 2\tMechanic:Fire\nSkill:T\tActiveSkillTypes 3\tMechanic:UsableWhileMoving\nSkill:T\tMinionActiveSkillTypes 1\tMechanic:Cold\nStatSet:T\tImplicitStats\tStat:can_perform_skill_while_moving\nStatSet:T\tFloatStats\tStat:chance\n");
    var r = profiling::Graph {}; var next = profiling::Snapshot { r }; t.truth(next.load_facts(d));
    var ctx = profiling::SupportContexts {}; ctx.index_contexts(next); var ok = str("");
    profiling::mechanic_checks(old, next, ctx, changes, "", ok);
    t.equal(split(trim(ok), '\n').len, 1);
}

fn test_trigger_and_command(t: Test&) {
    let rows = "Gem:Metadata/T#T\tprimary\tSkill:T\nSkill:T\tCooldown\t=1-20:0\nGem:Metadata/T#T\tadditional effect\tSkill:B\nSkill:B\tname\t=Blast\nSkill:B\tActiveSkillTypes 1\tMechanic:Triggered\nSkill:B\tCooldown\t=1-20:150\nGem:Metadata/T#T\tminion command\tSkill:C\nSkill:C\tname\t=Bombard\nSkill:C\tCooldown\t=1:12000\n";
    var g = profiling::Graph {}; var s = profiling::Snapshot { g }; t.truth(s.load_facts(rows));
    let body = "The triggered Blast skill has a default [[cooldown]] of 0.15 seconds. Next.\nThis skill grants a [[Command]] skill, \"Old Name\", which deals damage. It has a cooldown of 12 seconds.\n";
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    var prose = str(profiling::evidence_header()); profiling::editor_statements(body, 3, "Blast", 88, "Metadata/T#T", "", "Blast", "1.0", prose);
    var checks = str("");
    t.truth(profiling::editor_checks(s, c, s, c, "article\trevision\tdraft\thold\nBlast\t88\tMetadata/T#T\t\n", prose, checks));
    for key in ["Cooldown\t150\tadditional effect\tConsistent\tSkill:B", "Cooldown\t12000\tminion command\tConsistent\tSkill:C", "Command\tOld Name\t\tReview\tSkill:C\t\tBombard"] { t.truth(find(checks, key) >= 0); }
}

fn test_client_list(t: Test&) {
    let rows = "Item:Metadata/M\tvariant\tGem:Metadata/M#M\nGem:Metadata/M#M\tprimary\tSkill:M\nSkill:M\tActiveSkillTypes 1\tMechanic:Minion\nSkill:M\tActiveSkillTypes 2\tMechanic:Immune\nItem:Metadata/S\tvariant\tGem:Metadata/S#S\nGem:Metadata/S#S\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\nSkill:S\tAllowedActiveSkillTypes 1\tMechanic:Minion\nSkill:S\tExcludedActiveSkillTypes 1\tMechanic:Immune\nItem:Metadata/B\tvariant\tGem:Metadata/M#M\nItem:Metadata/B\tvariant\tGem:Metadata/S#S\n";
    var g = profiling::Graph {}; var s = profiling::Snapshot { g }; t.truth(s.load_facts(rows));
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    let source = "patch\tbase\tsupport\n1.0\tMetadata/M\tMetadata/S\n1.0\tMetadata/B\tMetadata/S\n";
    var report = str("");
    t.truth(profiling::client_checks(s, c, "1.0", source, report));
    t.truth(find(report, "\tReview\tprimary Skill:M=X [Mechanic:Immune]") >= 0);
    t.truth(find(report, "\tUnresolved\t") >= 0);
    t.truth(!profiling::client_checks(s, c, "1.1", source, report));
}

fn test_review_queue(t: Test&) {
    let rows = "article\trevision\tdraft\thold\tline\tkind\tvalue\tdetail\tresult\tentity\tprevious\tcurrent\tquote\nA\t1\tA\t\t8\tRecommended\tPower\tt1_1\tNew conflict\tSkill:S\tP\tX\tfirst\nB\t2\tB\t\t3\tRecommended\tPower\tt1_1\tReview\tSkill:S\tX\tX\tsecond\nC\t3\tC\t\t4\tRecommended\tPower\tt1_1\tReview\tSkill:S\tX\tX\tthird\nD\t4\tD\tOld\t1\tRecommended\tPower\tt1_1\tHeld\tSkill:S\tP\tX\tarchived\n";
    let previous = "header\n1\tx\ty\tGem:A\tSkill:S\tConsistent\tP\n";
    let current = "header\n2\tx\tz\tGem:A\tSkill:T\tConsistent\tP\n2\tb\ty\tGem:B\tSkill:S\tReview\tX\n2\tc\tq\tGem:C\t\tUnresolved\t\n";
    var queue = str(""); profiling::review_queue(rows, previous, current, queue);
    t.truth(find(queue, "first\tListed\tNot listed\n") >= 0);
    t.truth(find(queue, "second\tUnknown\tListed\n") >= 0);
    t.truth(find(queue, "third\tUnknown\tUnknown\n") >= 0);
    t.truth(find(queue, "archived") < 0);
}

fn test_experiment_coverage(t: Test&) {
    let rows = "active\tsupport\tprevious\tcurrent\tactor\nA\tX\tP\tN\teffect\nA\tY\tP\tN\teffect\nB\tY\tN\tP\tminion\nB\tY\tN\tP\tminion\n";
    var result = str(""); profiling::priorities(rows, result);
    t.equal(result[..], "gain\tactive\tsupport\tprevious\tcurrent\tactor\n3\tA\tX\tP\tN\teffect\n3\tB\tY\tN\tP\tminion\n");
}
