import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_series(t: Test&) {
    t.equal(profiling::curve_change("1:7, 2:6, 3-4:5", "1-2:6, 3-4:4"), "decreased");
    t.equal(profiling::curve_change("1:7, 2:6", "1-2:7"), "increased");
    t.equal(profiling::curve_change("1:7, 2:6", "1:5, 2:8"), "mixed");
    t.equal(profiling::curve_change("1:7, 3:6", "1-3:5"), "");
    t.equal(profiling::curve_change("1-2:7, 2:6", "1-2:5"), "");
    t.equal(profiling::curve_change("1:7", "1:not-a-value"), "");
}

fn test_patterns(t: Test&) {
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    let initial = "Skill:A\tActiveSkillTypes 1\tMechanic:Hit\nSkill:B\tIsSupport\t=true\nSkill:C\tActiveSkillTypes 2\tMechanic:Hit\n";
    let next = "Skill:A\tActiveSkillTypes 2\tMechanic:Hit\nSkill:C\tActiveSkillTypes 1\tMechanic:Hit\nSkill:B\tIsSupport\t=true\nSkill:A\tActiveSkillTypes 1\tMechanic:Move\nSkill:B\tAddedActiveSkillTypes 1\tMechanic:Move\nSkill:New\tActiveSkillTypes 1\tMechanic:Move\n";
    let previous = str(initial, "Skill:A\tCost Mana\t=1:8\nSkill:C\tCost Mana\t=1:5\n");
    let current = str(next, "Skill:A\tCost Mana\t=1:4\nSkill:C\tCost Mana\t=1:2\n");
    t.truth(old.load_facts(previous)); t.truth(now.load_facts(current));
    var delta = str("header\n"); var impact = str(""); var report = str("");
    old.differences(now, "removed", delta, impact); now.differences(old, "added", delta, impact);
    profiling::change_groups(old, now, delta, report);
    t.truth(find(report, "2\tadded\tMechanic:Move\tSkill:B\tAddedActiveSkillTypes") >= 0);
    t.truth(find(report, "2\tdecreased\tCost Mana\tSkill:A") >= 0);
    t.is_false(find(report, "Hit") >= 0 || find(report, "Skill:New") >= 0);
}

fn test_base_support_gates(t: Test&) {
    var graph = profiling::Graph {}; var s = profiling::Snapshot { graph };
    let links = "Gem:Fire\tprimary\tSkill:Fire\nGem:Copy\tprimary\tSkill:Fire\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:Fire\nSkill:A\tAllowedActiveSkillTypes 2\tMechanic:Hit\nSkill:A\tAllowedActiveSkillTypes 3\tMechanic:AND\n";
    let rules = "Skill:A\tExcludedActiveSkillTypes 1\tMechanic:Triggered\nSkill:A\tExcludedActiveSkillTypes 2\tMechanic:Hit\nSkill:A\tExcludedActiveSkillTypes 3\tMechanic:NOT\nSkill:A\tExcludedActiveSkillTypes 4\tMechanic:OR\n";
    let skill = "Skill:Fire\tActiveSkillTypes 1\tMechanic:Hit\nSkill:Fire\tActiveSkillTypes 2\tMechanic:Fire\n";
    let data = str(links, rules, skill);
    t.truth(s.load_facts(data));
    var table = profiling::SupportMatrix {}; table.build_matrix(s);
    t.equal(table.cells[..], "P");
    for suffix, i in [
        "Skill:Fire\tActiveSkillTypes 3\tMechanic:Triggered\n",
        "Skill:Fire\tCannotBeSupported\t=true\n",
        "Skill:Fire\tMinionActiveSkillTypes 1\tMechanic:Fire\n",
        "Skill:A\tSupportWeaponRestrictions\tWeaponClass:Bow\n",
        "Skill:A\tAllowedActiveSkillTypes 5\tMechanic:Hit\n",
        "Skill:Fire\tAddTypes 1\tMechanic:Hit\n",
        "Skill:Fire\tprimary\tStatSet:Fire\nStatSet:Fire\tImplicitStats\tStat:display_no_sockets\n",
        "Skill:A\tAllowedActiveSkillTypes 1\tMechanic:Cold\n",
        "Skill:A\tAllowedActiveSkillTypes 33\tMechanic:Cold\n"
    ] {
        let other_data = str(data, suffix);
        var h = profiling::Graph {}; var other = profiling::Snapshot { h }; t.truth(other.load_facts(other_data));
        var next = profiling::SupportMatrix {}; next.build_matrix(other);
        t.equal(next.cells[..], ["X", "B", "M", "W", "?", "Q", "S", "?", "?"][i]);
    }
}

fn test_support_matrix_changes(t: Test&) {
    let links = "Gem:G\tprimary\tSkill:G\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:Fire\nSkill:A\tAllowedActiveSkillTypes 2\tMechanic:Move\nSkill:G\tActiveSkillTypes 1\tMechanic:Trap\n";
    let current = str("Gem:Extra\tprimary\tSkill:Extra\nGem:B\tprimary\tSkill:B\nSkill:B\tIsSupport\t=true\nSkill:G\tActiveSkillTypes 2\tMechanic:Move\n", links);
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    t.truth(old.load_facts(links)); t.truth(now.load_facts(current));
    var a = profiling::SupportMatrix {}; var b = profiling::SupportMatrix {};
    a.build_matrix(old); b.build_matrix(now);
    var changes = str(""); profiling::support_changes(old, a, now, b, changes);
    t.equal(changes[..], "active\tsupport\tprevious\tcurrent\nSkill:G\tSkill:A\tN\tP\n");
}
