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
    var changes = str(""); var roster = str(""); profiling::support_changes(old, a, now, b, changes, roster);
    t.equal(changes[..], "active\tsupport\tprevious\tcurrent\nSkill:G\tSkill:A\tN\tP\n");
}

fn test_note_claims(t: Test&) {
    let links = "Article:Trap\tdraft\tGem:T\nGem:T\tprimary\tSkill:Throw\nGem:T\tadditional effect\tSkill:Hit\nSkill:Throw\tname\t=Trap\nSkill:Throw\tActiveSkillTypes 1\tMechanic:Attack\nSkill:Throw\tprimary\tStatSet:Throw\nSkill:Hit\tname\t=Blast\nSkill:Hit\tActiveSkillTypes 1\tMechanic:Attack\nSkill:Hit\tActiveSkillTypes 2\tMechanic:Hit\nSkill:Hit\tprimary\tStatSet:Blast\n";
    let left = str(links, "StatSet:Blast\tBaseMultiplier\t=1-5:5800, 20:29800\n");
    let right = str(links, "StatSet:Blast\tBaseMultiplier\t=5:6000, 20:34900\n");
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    t.truth(old.load_facts(left)); t.truth(now.load_facts(right));
    let note = "{{il|Trap}}'s Blast now deals 160%-450% of attack damage at gem levels 5-20 (previously 158-398%).\n";
    var report = str(""); profiling::note_checks(old, now, note, 17, report);
    t.truth(find(report, "Trap\t17\tAttack damage\t5\t158%\t160%\t158%\t160%\tMatch\tStatSet:Blast") >= 0);
    t.truth(find(report, "20\t398%\t450%\t398%\t449%\tDiscrepancy") >= 0);
    var missing = str(""); profiling::note_checks(old, now, "{{il|Trap}} now deals 160%-449% of attack damage at gem levels 5-20 (previously 158-398%).", 17, missing);
    t.truth(find(missing, "Unresolved") >= 0);
    var bad = str(""); profiling::note_checks(old, now, "{{il|Trap}}'s Blast now deals 160%-449% of attack damage at gem levels 6-20 (previously 158-398%).", 17, bad);
    t.truth(find(bad, "Unresolved") >= 0);
}

fn test_note_grammar(t: Test&) {
    var claims: profiling::NoteCheck[>..] = [];
    profiling::parse_notes("{{il|Arc}} now deals 12%-50% of attack damage at gem levels 7-2 (previously 15-30%).\n{{il|Arc}} now deals 12%-50% of spell damage at gem levels 2-7 (previously 15-30%).\n* {{il|Shot}} reduced by approximately 10%.\n", claims);
    t.equal(claims.len, 0);
    profiling::parse_notes("The mana costs of various [[Crossbow]] skills have been reduced:\n* {{il|Shot}} reduced by approximately 10%.\n{{il|Arc}}’s Movement Speed Penalty while channeling is now 35% (from 70%).\n{{il|Slow}} Support no longer has a Mana Cost Multiplier (previously 120%).\n* {{il|Unrelated}} reduced by approximately 30%.\n", claims);
    t.equal(claims.len, 3); t.equal(claims[0].level, 20); t.equal(claims[1].previous, 70); t.equal(claims[2].current, 100);
}

fn test_note_ambiguity(t: Test&) {
    let links = "Article:Focus\tdraft\tGem:F\nGem:F\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\n";
    let left = str(links, "Skill:S\tCostMultiplier\t=1:120\n");
    let notes = "{{il|Focus}} Support no longer has a Mana Cost Multiplier (previously 120%).";
    var g = profiling::Graph {}; var old = profiling::Snapshot { g }; t.truth(old.load_facts(left));
    for suffix in ["Skill:S\tCostMultiplier\t=1:100\n", "Skill:S\tCostMultiplier\t=1:140\n", "Gem:F\tprimary\tSkill:B\nSkill:B\tIsSupport\t=true\n"] {
        let right = str(links, "Skill:S\tCostMultiplier\t=1:100\n", suffix);
        var h = profiling::Graph {}; var now = profiling::Snapshot { h }; t.truth(now.load_facts(right));
        var report = str(""); profiling::note_checks(old, now, notes, 9, report);
        t.truth(find(report, "Unresolved") >= 0);
    }
}

fn test_topic_links(t: Test&) {
    var topics = profiling::TopicRules {}; topics.load_topics();
    var f = profiling::Facts {};
    for id in ["base_chance_to_poison_on_hit_%", "base_chance_to_poison_on_hit_%_vs_non_poisoned_enemies", "can_perform_skill_while_moving", "UsableWhileMoving"] {
        topics.topic_link(f, "Stat", id);
    }
    topics.topic_link(f, "Mechanic", "UsableWhileMoving");
    t.equal(f.rows[..], "Stat:base_chance_to_poison_on_hit_%\tcurated topic\tTopic:Poison\nStat:can_perform_skill_while_moving\tcurated topic\tTopic:Movement while using skills\nMechanic:UsableWhileMoving\tcurated topic\tTopic:Movement while using skills\n");
    t.truth(topics.mechanics.contains("Triggered")); t.truth(topics.stats.contains("companion_maximum_life_+%"));
}

fn test_support_roster(t: Test&) {
    let links = "Gem:G\tprimary\tSkill:G\nGem:A\tprimary\tSkill:A\nSkill:A\tIsSupport\t=true\nSkill:A\tAllowedActiveSkillTypes 1\tMechanic:Fire\nSkill:G\tActiveSkillTypes 1\tMechanic:Fire\n";
    let previous = str(links, "Gem:Old\tprimary\tSkill:Old\nSkill:Old\tActiveSkillTypes 1\tMechanic:Fire\n");
    let current = str(links, "Gem:B\tprimary\tSkill:B\nSkill:B\tIsSupport\t=true\nSkill:B\tAllowedActiveSkillTypes 1\tMechanic:Fire\nGem:No\tprimary\tSkill:No\nSkill:No\tActiveSkillTypes 1\tMechanic:Cold\n");
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    t.truth(old.load_facts(previous)); t.truth(now.load_facts(current));
    var a = profiling::SupportMatrix {}; var b = profiling::SupportMatrix {}; a.build_matrix(old); b.build_matrix(now);
    var changes = str(""); var roster = str(""); profiling::support_changes(old, a, now, b, changes, roster);
    t.equal(changes[..], "active\tsupport\tprevious\tcurrent\n");
    t.equal(roster[..], "side\tactive\tsupport\nadded\tSkill:G\tSkill:B\nremoved\tSkill:Old\tSkill:A\n");
}
