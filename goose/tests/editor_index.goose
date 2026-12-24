import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_editor_evidence_index(t: Test&) {
    let extra = "Item:I\tname\t=Power\nGem:A\tCooldown\t=1:9\nSkill:S\tBaseMultiplier\t=1:9\nStatSet:T\tname\t=Power\nSkill:S\tCooldown extra\t=1:9\nSkill:S\tCooldown\tStatSet:T\n";
    let rows = str(extra, "Gem:A\tname\t=Power\nGem:A\tprimary\tSkill:S\nSkill:S\tIsSupport\t=true\nSkill:S\tname\t=Skill name\nSkill:S\tCooldown\t=1:3\nStatSet:T\tBaseMultiplier\t=1:40\n");
    for ambiguous in [false, true] {
        let data = str(rows, if ambiguous { "Gem:B\tname\t=Power\nGem:B\tprimary\tSkill:Q\nSkill:Q\tIsSupport\t=true\nSkill:S\tname\t=Another name\nSkill:S\tCooldown\t=1:3\nStatSet:T\tBaseMultiplier\t=1:60\n" } else { "" });
        var graph = profiling::Graph {}; var s = profiling::Snapshot { graph }; t.truth(s.load_facts(data));
        let gem = s.node_id("Gem:A"); let skill = s.node_id("Skill:S"); let stats = s.node_id("StatSet:T");
        var index = profiling::EditorIndex {}; index.index_editor(s);
        let sup = index.supports.get("Power"); t.truth(sup != null); guard sup else { return; }
        let name = index.names.get(skill); t.truth(name != null); guard name else { return; }
        t.equal(sup, if ambiguous { -1 } else { skill });
        t.equal(name[..], if ambiguous { "" } else { "Skill name" });
        t.equal(index.numeric_reading(skill, 0), if ambiguous { -1 } else { 3 });
        t.equal(index.numeric_reading(stats, 1), if ambiguous { -1 } else { 10040 });
        t.truth(!index.series.contains(gem)); t.truth(!index.names.contains(stats));
    }
}
