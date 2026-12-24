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
