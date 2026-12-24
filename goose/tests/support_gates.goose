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

fn test_profile_interning(t: Test&) {
    let source = "Gem:A\tprimary\tSkill:A\nSkill:A\tActiveSkillTypes 1\tMechanic:Hit\nSkill:A\tActiveSkillTypes 2\tMechanic:Attack\nSkill:A\tWieldableClasses\tWeaponClass:Bow\nSkill:A\tWieldableClasses\tWeaponClass:Axe\nGem:B\tprimary\tSkill:B\nSkill:B\tActiveSkillTypes 2\tMechanic:Hit\nSkill:B\tActiveSkillTypes 1\tMechanic:Attack\nSkill:B\tWieldableClasses\tWeaponClass:Axe\nSkill:B\tWieldableClasses\tWeaponClass:Bow\nGem:C\tprimary\tSkill:C\nSkill:C\tActiveSkillTypes 1\tMechanic:Hit\nSkill:C\tActiveSkillTypes 2\tMechanic:Attack\nSkill:C\tWieldableClasses\tWeaponClass:Bow\nGem:D\tprimary\tSkill:D\nSkill:D\tActiveSkillTypes 1\tMechanic:Hit\nSkill:D\tActiveSkillTypes 2\tMechanic:Attack\nSkill:D\tAddTypes 1\tMechanic:Hit\nGem:E\tprimary\tSkill:E\nSkill:E\tActiveSkillTypes 1\tMechanic:Hit\nSkill:E\tActiveSkillTypes 2\tMechanic:Attack\nSkill:E\tWieldableClasses\tWeaponClass:Bow\nSkill:E\tWieldableClasses 1\tWeaponClass:Bow\nGem:S\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\nSkill:S\tAllowedActiveSkillTypes 1\tMechanic:Hit\nSkill:S\tSupportWeaponRestrictions\tWeaponClass:Bow\n";
    var graph = profiling::Graph {}; var s = profiling::Snapshot { graph }; t.truth(s.load_facts(source));
    var m = profiling::SupportMatrix {}; m.build_matrix(s);
    t.equal(m.cells.len, 2); t.equal(m.offsets.len, 5);
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    t.equal(c.offsets.len, 5);
    t.equal(c.offsets[0], c.offsets[1]); t.truth(c.offsets[2] != c.offsets[0]);
    for code, i in "WWPQW" { t.equal(c.code_at(i, 0), code); }
    // A profile cached for the contextless matrix must not apply to a
    // concrete weapon choice, linked support or quality switch.
    let support = s.node_id("Skill:S");
    t.equal(c.predict(s, s.node_id("Skill:A"), support, false, "gem", "Bow", "", -1), 'P');
    t.equal(c.predict(s, s.node_id("Skill:B"), support, false, "gem", "Axe", "", -1), 'D');
    t.equal(c.predict(s, s.node_id("Skill:D"), support, false, "gem", "Bow", "on", -1), 'P');
    var matrix = str(""); c.context_matrix(s, matrix);
    t.equal(matrix[..], "effect\tactor\tSkill:S\nSkill:A\teffect\tW\nSkill:B\teffect\tW\nSkill:C\teffect\tP\nSkill:D\teffect\tQ\nSkill:E\teffect\tW\n");
}

fn test_dense_types_cross_word_boundaries(t: Test&) {
    var rows = str("Gem:A\tprimary\tSkill:A\nSkill:A\tActiveSkillTypes 1\tMechanic:T63\nSkill:A\tActiveSkillTypes 2\tMechanic:T64\nSkill:A\tActiveSkillTypes 3\tMechanic:T127\nSkill:A\tActiveSkillTypes 4\tMechanic:T128\n");
    for i in 145 { format(rows, "Gem:S", i, "\tprimary\tSkill:S", i, "\nSkill:S", i, "\tIsSupport\t=true\nSkill:S", i, "\tAllowedActiveSkillTypes 1\tMechanic:T", i, "\n"); }
    for i in 2 {
        format(rows, "Gem:Mix", i, "\tprimary\tSkill:Mix", i, "\nSkill:Mix", i, "\tIsSupport\t=true\nSkill:Mix", i, "\tAllowedActiveSkillTypes 1\tMechanic:T", 127 + i, "\nSkill:Mix", i, "\tAllowedActiveSkillTypes 2\tMechanic:T64\nSkill:Mix", i, "\tAllowedActiveSkillTypes 3\tMechanic:AND\nSkill:Mix", i, "\tExcludedActiveSkillTypes 1\tMechanic:T", 144 - i * 16, "\n");
    }
    var graph = profiling::Graph {}; var s = profiling::Snapshot { graph }; t.truth(s.load_facts(rows));
    var m = profiling::SupportMatrix {}; m.build_matrix(s);
    var c = profiling::SupportContexts {}; c.index_contexts(s);
    t.equal(c.domain.count, 145); t.equal(c.present.len, 3);
    for code, i in m.cells {
        let expected = if i == 146 { 'X' } else if contains([63, 64, 127, 128, 145], i) { 'P' } else { 'N' };
        t.equal(code, expected); t.equal(c.code_at(0, i), expected);
    }
}

fn test_shared_roster_keeps_primary_order_and_actor_semantics(t: Test&) {
    let facts = "Item:Grant\tgrants\tSkill:B\nGem:A\tprimary\tSkill:A\nGem:B\tprimary\tSkill:B\nGem:A\tprimary\tSkill:A\nGem:A\tadditional effect\tSkill:C\nGem:S\tprimary\tSkill:S\nGem:S\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\nSkill:S\tAllowedActiveSkillTypes 1\tMechanic:Fire\nSkill:A\tActiveSkillTypes 1\tMechanic:Fire\nSkill:A\tMinionActiveSkillTypes\tMechanic:Fire\nSkill:B\tActiveSkillTypes 1\tMechanic:Fire\nSkill:B\tMinionActiveSkillTypes 1\tMechanic:Fire\nSkill:B\tAddMinionTypes 1\tMechanic:Cold\nSkill:C\tActiveSkillTypes 1\tMechanic:Fire\n";
    var graph = profiling::Graph {}; var s = profiling::Snapshot { graph };
    t.truth(s.load_facts(facts));
    var separate = profiling::SupportMatrix {}; separate.build_matrix(s);
    var context = profiling::SupportContexts {}; context.index_contexts(s);
    var matrix = profiling::SupportMatrix {}; var shared = profiling::SupportContexts {};
    shared.index_roster(s, matrix); matrix.matrix_codes(s, shared); shared.context_codes(s);
    var baseline = str(""); var candidate = str("");
    separate.matrix_tsv(s, baseline); matrix.matrix_tsv(s, candidate);
    t.equal(baseline, "active\tSkill:S\nSkill:A\tM\nSkill:B\tQ\n");
    t.equal(candidate, baseline);
    baseline.clear(); candidate.clear();
    context.context_matrix(s, baseline); shared.context_matrix(s, candidate);
    t.equal(baseline, "effect\tactor\tSkill:S\nSkill:B\teffect\tP\nSkill:B\tminion\tQ\nSkill:A\teffect\tP\nSkill:C\teffect\tP\n");
    t.equal(candidate, baseline);
}
