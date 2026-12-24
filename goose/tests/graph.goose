import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_graph(t: Test&) {
    var g = profiling::Graph {};
    g.table(2);
    g.table(0);
    g.table(2);
    g.relation(0, 2, 4);
    g.add(0, 1, 0);
    g.add(0, 1, 2);
    g.add(1, 1, 0);
    g.relation(2, 0, 1);
    g.add(1, 0, 0);
    g.relation(0, 0, 3);
    g.add(1, 1, 0);
    t.truth(g.valid());
    t.equal(g.owner(3), 2);
    var elements: i32[>..] = [];
    g.each(0, false) { e => elements.push(e.element); };
    t.equal(elements.len, 2);
    t.equal(elements[0], 2);
    t.equal(elements[1], 0);
    var count = 0;
    g.each(3, true) { e => count++; };
    t.equal(count, 3);
    var reached: i64[>..] = [];
    g.impact(0, 5) { node, depth => reached.push(node * 10 + depth); };
    t.equal(reached.len, 2);
    t.equal(reached[0], 31);
    t.equal(reached[1], 12);
    g.impact(0, 1) { node, depth => reached.push(node); };
    t.equal(reached.len, 3);
    var indirect = 0;
    g.impact_many([0, 0, 1], 2) { node, depth, via =>
        indirect++; t.equal(node, 3); t.equal(depth, 1); t.equal(via, 0);
    };
    t.equal(indirect, 1);
    g.heads[3].incoming = -1;
    t.is_false(g.valid());
}

fn test_review_dependencies(t: Test&) {
    var g = profiling::Graph {};
    g.table(3); g.table(0); g.table(2);
    g.relation(0, 2, 1);
    g.add(0, 1, 0); g.add(0, 1, 1); g.add(2, 0, 0);
    g.relation(0, 2, 2);
    g.relation(2, 0, 0);
    g.add(1, 0, 0);
    let evidence = g.dependencies();
    t.equal(evidence.len, 3);
    t.equal(evidence[0].occurrences, 3);
    t.equal(evidence[0].sources, 2);
    t.equal(evidence[0].first, 0);
    t.equal(evidence[1].first, -1);
    t.equal(evidence[1].sources, 0);
    t.equal(evidence[2].first, 3);
}

fn test_review_neighborhood(t: Test&) {
    var g = profiling::Graph {};
    g.table(4); g.relation(0, 0, 0);
    g.add(0, 1, 0); g.add(0, 1, 1); g.add(1, 1, 0); g.add(2, 0, 0); g.add(2, 3, 0);
    let roots: i32[2] = [0, 1];
    var count = 0;
    g.neighborhood(roots) { edge =>
        t.is_false(edge.dst == 3); count++;
    };
    t.equal(count, 4);
}

fn test_relationship_snapshot(t: Test&) {
    var f = profiling::Facts {};
    f.fact_link("Monster", "runner", "Mods", "Modifier", "Fast");
    f.fact_link("Monster", "runner", "Mods", "Modifier", "Fast");
    f.note("Modifier", "Fast", "text", "Speed\nbonus");
    t.equal(f.rows[..], "Monster:runner\tMods\tModifier:Fast\nMonster:runner\tMods\tModifier:Fast\nModifier:Fast\ttext\t=Speed bonus\n");
    var d = profiling::DraftFields {};
    t.truth(d.parse_fields("{{Mod\n|id=Fast\n|stat1_id=speed\n|stat1_min=3\n|stat1_max=7\n|stat_text=More speed\n}}"));
    f.attributes("Modifier", "Fast", d);
    t.truth(find(f.rows, "Modifier:Fast\tstat1\tStat:speed\n") >= 0);
    t.truth(find(f.rows, "Modifier:Fast\tstat1_max\t=7\n") >= 0);
}

fn test_named_impact(t: Test&) {
    var a = profiling::Graph {}; var b = profiling::Graph {};
    var old = profiling::Snapshot { a }; var now = profiling::Snapshot { b };
    let original = "Area:X\tpack\tMonster:A\nMonster:A\tuses\tSkill:S\nSkill:S\tcast\t=200\nMonster:A\tuses\tSkill:S\n";
    t.truth(old.load_facts(original));
    t.truth(now.load_facts("Skill:S\tcast\t=400\nMonster:A\tuses\tSkill:S\nArea:X\tpack\tMonster:A\n"));
    var delta = str(""); var impact = str("");
    old.differences(now, "removed", delta, impact);
    t.truth(find(delta, "removed\t1\tMonster:A\tuses\tSkill:S") >= 0);
    t.truth(find(impact, "removed\t1\tArea:X\tMonster:A") >= 0);
    var c = profiling::Graph {}; var invalid = profiling::Snapshot { c };
    t.is_false(invalid.load_facts("Monster:A\tuses\t\n"));
    var d = profiling::Graph {}; var other = profiling::Snapshot { d };
    t.truth(other.load_facts("Monster:A\tuses\tSkill:S\nSkill:S\tcast\t=200\nMonster:A\tuses\tSkill:S\nArea:X\tpack\tMonster:A\n"));
    delta.clear(); impact.clear(); old.differences(other, "removed", delta, impact);
    t.equal(delta.len, 0); t.equal(impact.len, 0);
}

fn test_skill_paths(t: Test&) {
    var f = profiling::Facts {};
    var path = profiling::LevelSeries {};
    path.point(1, 0); path.point(2, 0); path.point(3, -20); path.point(6, -20);
    path.flush(f, "StatSet", "fire", "damage");
    t.equal(f.rows[..], "StatSet:fire\tdamage\t=1-2:0, 3:-20, 6:-20\n");
    let graph = "Gem:Fire\tprimary\tSkill:S\nSkill:S\tprimary\tStatSet:fire\nStatSet:fire\tstat\tStat:damage\n";
    let before = str(graph, f.rows); let after = str(graph, "StatSet:fire\tdamage\t=1-3:0, 6:-20\n");
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    t.truth(old.load_facts(before)); t.truth(now.load_facts(after));
    var delta = str(""); var impact = str("");
    now.differences(old, "added", delta, impact);
    t.equal(impact[..], "added\t1\tSkill:S\tStatSet:fire\nadded\t2\tGem:Fire\tSkill:S\n");
}
