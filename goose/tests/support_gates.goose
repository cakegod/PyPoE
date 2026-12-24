import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_postfix_boundaries(t: Test&) {
    var rows = str("Gem:J\tprimary\tSkill:J\nSkill:J\tActiveSkillTypes 1\tMechanic:Hit\n");
    fn token(s: u8[:], i: i64, v: u8[:]) { format(rows, "Skill:", s, "\tAllowedActiveSkillTypes ", i, "\tMechanic:", v, "\n"); }
    for s in ["Wide", "Lost", "Tail", "Underflow", "Sparse", "Unnumbered", "Excluded"] {
        format(rows, "Gem:", s, "\tprimary\tSkill:", s, "\nSkill:", s, "\tIsSupport\t=true\n");
    }
    for i in 31 {
        token("Wide", i + 1, if i == 0 { "Hit" } else { "Miss" });
        token("Lost", i + 1, "Miss");
    }
    token("Wide", 32, "AND"); token("Lost", 32, "OR");
    for v, i in ["Hit", "Miss", "AND", "NOT", "Hit", "AND", "Miss", "OR"] { token("Tail", i + 1, v); }
    token("Underflow", 1, "Hit"); token("Underflow", 2, "AND");
    token("Sparse", 2, "Hit"); token("Unnumbered", 0, "Hit");
    token("Excluded", 2, "Hit");
    rows.append("Skill:Excluded\tExcludedActiveSkillTypes 1\tMechanic:Hit\n");
    var graph = profiling::Graph {}; var s = profiling::Snapshot { graph }; t.truth(s.load_facts(rows));
    var m = profiling::SupportMatrix {}; m.build_matrix(s); t.equal(m.cells[..], "PNP???X");
    var c = profiling::SupportContexts {}; c.index_contexts(s); t.equal(c.codes[..], m.cells[..]);
    var report = str(""); profiling::mechanic_checks(s, s, c, "", "", report);
    t.truth(find(report, "No passing actor\tSkill:Excluded\t") >= 0);
}

fn test_weapon_gate_slices(t: Test&) {
    var rows = str("Gem:J\tprimary\tSkill:J\nSkill:J\tActiveSkillTypes 1\tMechanic:Hit\nSkill:J\tWieldableClasses\tWeaponClass:Bow\nSkill:J\tWieldableClasses\tWeaponClass:Axe\n");
    for s in ["Numbered", "Unrestricted", "Bow", "All", "Sword"] {
        format(rows, "Gem:", s, "\tprimary\tSkill:", s, "\nSkill:", s, "\tIsSupport\t=true\nSkill:", s, "\tAllowedActiveSkillTypes 1\tMechanic:Hit\n");
    }
    rows.append("Skill:Numbered\tSupportWeaponRestrictions 1\tWeaponClass:Bow\nSkill:Bow\tSupportWeaponRestrictions\tWeaponClass:Bow\nSkill:All\tSupportWeaponRestrictions\tWeaponClass:Bow\nSkill:All\tSupportWeaponRestrictions\tWeaponClass:Axe\nSkill:Sword\tSupportWeaponRestrictions\tWeaponClass:Sword\n");
    var graph = profiling::Graph {}; var s = profiling::Snapshot { graph }; t.truth(s.load_facts(rows));
    var c = profiling::SupportContexts {}; c.index_contexts(s); t.equal(c.codes[..], "DPWPD");
    let a = s.node_id("Skill:J"); let bow = s.node_id("Skill:Bow");
    t.equal(c.predict(s, a, bow, false, "gem", "Bow", "", -1), 'P');
    t.equal(c.predict(s, a, bow, false, "gem", "Axe", "", -1), 'D');
}
