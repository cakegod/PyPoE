import game from "../../game";
import profiling from "..";
import testing from "../../../tools/vendor/goose-test/testing";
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

fn test_graph_checks_both_indexes(t: Test&) {
    var g = profiling::Graph {};
    g.table(2); g.table(0); g.table(2);
    g.relation(0, 2, 0);
    g.add(0, 0, 0); g.add(1, 0, 0); g.add(0, 1, 0); g.add(0, 0, 1);
    // Edge 3 follows edge 2 at its source, but edge 1 at its destination.
    let e = g.edges[3];
    for wrong in [-2, -1, 0, 1, 3, 4] {
        g.edges[3].next = wrong as i32;
        t.is_false(g.valid());
    }
    g.edges[3] = e;
    for wrong in [-2, -1, 0, 2, 3, 4] {
        g.edges[3].prev = wrong as i32;
        t.is_false(g.valid());
    }
    g.edges[3] = e;
    g.edges[3].src = 2; t.is_false(g.valid());
    g.edges[3] = e;
    g.edges[3].dst = -1; t.is_false(g.valid());
    g.edges[3] = e;
    g.relations[0].source = 1; t.is_false(g.valid());  // empty table
    g.relations[0].source = 0; t.truth(g.valid());
}

fn test_impact_frontier_order(t: Test&) {
    var g = profiling::Graph {};
    g.table(10); g.relation(0, 0, 0);
    for link in [
        [2, 0], [3, 0], [2, 0], [4, 1], [3, 1],
        [5, 2], [6, 2], [1, 2], [6, 3], [7, 3], [7, 4], [0, 4],
        [8, 6], [9, 5], [8, 7], [2, 9],
    ] { g.add(link[0], link[1], 0); }
    t.truth(g.valid());
    let roots: i32[3] = [0, 0, 1];
    var reached = str("");
    g.impact_many(roots, 9) { node, depth, via => format(reached, node, ":", depth, ":", via, ";"); };
    t.equal(reached[..], "2:1:0;3:1:0;4:1:1;6:2:2;5:2:2;7:2:3;8:3:6;9:3:5;");
    reached.clear();
    g.impact_many(roots, 2) { node, depth, via => format(reached, node, ":", depth, ":", via, ";"); };
    t.equal(reached[..], "2:1:0;3:1:0;4:1:1;6:2:2;5:2:2;7:2:3;");
    g.impact_many(roots, 0) { node, depth, via => t.fail("zero hops"); };
    let empty: i32[0] = [];
    g.impact_many(empty, 9) { node, depth, via => t.fail("empty roots"); };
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

fn test_dependencies_unordered_occurrences(t: Test&) {
    var g = profiling::Graph {};
    g.table(4); g.table(0); g.table(2);
    g.relation(0, 2, 1);
    g.add(3, 0, 1); g.add(0, 0, 0); g.add(3, 1, 0);
    g.add(1, 0, 0); g.add(0, 0, 1); g.add(3, 1, 2);
    g.relation(0, 2, 2);
    g.relation(2, 0, 3);
    g.add(0, 0, 0); g.add(0, 1, 0); g.add(1, 3, 0);
    g.relation(2, 0, 4);
    g.add(1, 0, 0);
    t.truth(g.valid());
    let counts = g.dependencies();
    t.equal(counts.len, 4);
    t.equal(counts[0].first, 0);
    t.equal(counts[0].occurrences, 6);
    t.equal(counts[0].sources, 3);
    t.equal(counts[1].first, -1);
    t.equal(counts[1].occurrences, 0);
    t.equal(counts[1].sources, 0);
    t.equal(counts[2].first, 6);
    t.equal(counts[2].occurrences, 3);
    t.equal(counts[2].sources, 2);
    t.equal(counts[3].first, 9);
    t.equal(counts[3].sources, 1);
    // Every link still has the right endpoints but relation order is broken.
    g.edges[7].rel = 3;
    t.is_false(g.valid());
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

fn test_revision_impact(t: Test&) {
    var f = profiling::Facts {};
    let header = "article\trevision\tdraft\thold\n";
    let record = "Arc\t42\tMetadata/Items/Gems/A#Arc\tHistorical\n";
    t.truth(f.article_facts(str(header, record)));
    t.truth(find(f.rows, "Article:Arc\tdraft\tGem:Metadata/Items/Gems/A#Arc") >= 0);
    t.truth(find(f.rows, "Article:Arc\thold\t=Historical") >= 0);
    t.is_false(f.article_facts(str(header, record, record)));
    t.is_false(f.article_facts(str(header, "Arc\t0\tMetadata/Items/Gems/A#Arc\t\n")));
    t.is_false(profiling::mentions("Arcane Surge and Arctic Armour", "Arc"));
    t.truth(profiling::mentions("Arcane Surge and {{il|Arc}}’s cast speed", "Arc"));
}

fn test_article_paths(t: Test&) {
    let notes = "{\"query\":{\"pages\":[{\"ns\":0,\"title\":\"Version 1.0.1\",\"revisions\":[{\"revid\":7,\"slots\":{\"main\":{\"content\":\"* Arc costs more\"}}}]}]}}";
    var bullets = str("");
    t.equal(profiling::version_bullets(notes, "1.0.10", bullets), 0);
    t.equal(profiling::version_bullets(notes, "1.0.1.1", bullets), 7);
    var report = str("");
    var a = profiling::Graph {}; var b = profiling::Graph {};
    var old = profiling::Snapshot { a }; var now = profiling::Snapshot { b };
    t.truth(old.load_facts("Article:Arc\tdraft\tGem:A#Arc\nGem:A#Arc\tname\t=Arc"));
    t.truth(now.load_facts("Article:Arc\tdraft\tGem:A#Arc"));
    var previous = profiling::Paths {}; var current = profiling::Paths {};
    var delta = str(""); var impact = str("");
    old.differences(now, "removed", delta, impact, previous); now.differences(old, "added", delta, impact, current);
    profiling::article_paths("header\nArc\t91\tA#Arc\tHistorical\n", old, now, previous, current, bullets, 7, report);
    t.truth(find(report, "Arc\t91\tHistorical\tGem:A#Arc\t\t7\tName mention\tArc costs more") >= 0);
}

fn test_skill_path_beats_rendered_text(t: Test&) {
    var a = profiling::Graph {}; var b = profiling::Graph {};
    var old = profiling::Snapshot { a }; var now = profiling::Snapshot { b };
    let links = "Article:Trap\tdraft\tGem:T\nGem:T\tadditional effect\tSkill:S\nSkill:S\tprimary\tStatSet:F\n";
    let before = str(links, "Gem:T\ttext\t=old\nStatSet:F\tvalue\t=10\n");
    let after = str(links, "Gem:T\ttext\t=new\nStatSet:F\tvalue\t=20\n");
    t.truth(old.load_facts(before)); t.truth(now.load_facts(after));
    var delta = str(""); var impact = str("header\n"); var focused = profiling::Paths {}; var previous = profiling::Paths {}; var report = str("");
    now.differences(old, "added", delta, impact, focused);
    profiling::article_paths("header\nTrap\t12\tT\t\n", old, now, previous, focused, "", 0, report);
    t.truth(find(report, "Gem:T → Skill:S → StatSet:F") >= 0);
}

fn test_directed_witness(t: Test&) {
    var g = profiling::Graph {};
    g.table(5); g.relation(0, 0, 3);
    g.add(0, 1, 0); g.add(0, 1, 2); g.add(0, 2, 0);
    g.add(2, 3, 0); g.add(3, 4, 0); g.add(1, 4, 1); g.add(4, 1, 0);
    let path, found = g.witness(0, 4);
    t.truth(found); t.equal(path.len, 2);
    t.equal(g.edges[path[0]].element, 2); t.equal(g.edges[path[1]].dst, 4);
    let empty, same = g.witness(1, 1); t.truth(same); t.equal(empty.len, 0);
    let missing, reached = g.witness(4, 0); t.is_false(reached);
}

fn test_entity_lookup(t: Test&) {
    var ids = profiling::Identities {};
    ids.record("foo"); ids.record("foo"); ids.record(""); ids.record("a:b"); ids.record("foo");
    t.equal(ids.resolve(0, 4, "foo"), -2);
    t.equal(ids.resolve(0, 4, ""), -1);
    t.equal(ids.resolve(0, 4, "a:b"), 3);
    t.equal(ids.resolve(4, 1, "foo"), 4);
    t.equal(ids.resolve(0, 4, "absent"), -1);
}

fn test_first_spawn_weight(t: Test&) {
    let refs: u8[3] = [2, 1, 0]; let values: u8[3] = [0, 7, 9];
    let tags = game::Cells { refs, game::Kind.Unsigned, 3, 1, 4 };
    let weights = game::Cells { values, game::Kind.Unsigned, 3, 1, 4 };
    let short = game::Cells { values[..1], game::Kind.Unsigned, 1, 1, 4 };
    t.equal(profiling::spawn_slot(tags, weights, [true, true, true]), 0);
    t.equal(profiling::spawn_slot(tags, weights, [true, true, false]), 1);
    t.equal(profiling::spawn_slot(tags, weights, [false, false, false]), -1);
    t.equal(profiling::spawn_slot(tags, short, [true, true, true]), -2);
    t.equal(profiling::spawn_slot(tags, weights, [true]), -2);
}

fn test_tree_route(t: Test&) {
    var tree = game::PassiveTree {};
    let first = tree.node(42); let second = tree.node(123); let last = tree.node(0);
    tree.connect(first, 123); tree.connect(first, 999); tree.connect(second, 0); tree.complete();
    var g = profiling::Graph {}; g.topology(tree);
    t.truth(g.valid()); t.equal(g.edges.len, 4);
    let path, ok = g.witness(last as i32, first as i32);
    t.truth(ok); t.equal(path.len, 2); t.equal(g.edges[path[0]].dst, second);
}

fn test_export_keys(t: Test&) {
    var ids = profiling::Identities {};
    for key in ["same", "ok", "same", "", "bad\tfield", "same"] { ids.record(key); }
    var keys: bool[>..] = []; keys.resize(6, false);
    ids.mark_keys(keys, 0, 5); ids.mark_keys(keys, 5, 1);
    t.is_false(keys[0]); t.truth(keys[1]); t.is_false(keys[2]);
    t.is_false(keys[3]); t.is_false(keys[4]); t.truth(keys[5]);
}

fn test_build_scoped_keys(t: Test&) {
    var ids = profiling::Identities {}; ids.record("ok"); ids.record("");
    var text = str("");
    ids.append_key(text, "2@1.2", "Item", 0, 0, true);
    t.equal(text[..], "Item:ok"); text.clear();
    ids.append_key(text, "2@1.2", "Item", 1, 1, false);
    t.equal(text[..], "2@1.2/Item:1");
}

fn test_alternative_proofs(t: Test&) {
    var g = profiling::Graph {}; g.table(2); g.table(2); g.table(2);
    g.relation(0, 1, 1); g.add(0, 0, 0); g.add(0, 0, 1); g.add(0, 1, 2);
    g.relation(1, 2, 2); g.add(0, 0, 0); g.add(1, 0, 0); g.add(1, 1, 1);
    var results: i32[>..] = [];
    var paths = 0;
    g.compose(0, 2, 3) { a, b, kept =>
        t.equal(g.edges[a].dst, g.edges[b].src); paths++;
        if kept { results.push(g.edges[b].dst); }
    };
    t.equal(paths, 4); t.equal(results.len, 2); t.equal(results[0], 4); t.equal(results[1], 4);
    let rules = g.motifs(0, 2, 2);
    t.equal(rules.len, 1); t.equal(rules[0].paths, 4); t.equal(rules[0].sources, 1);
    t.equal(rules[0].first, 0); t.equal(rules[0].gap, 1);
}

fn test_seeded_diffusion(t: Test&) {
    var g = profiling::Graph {}; g.table(5); g.relation(0, 0, 0);
    g.add(0, 1, 0); g.add(2, 1, 0); g.add(3, 3, 0);
    var scores: f64[>..] = [];
    let r = g.diffuse(0, scores);
    t.truth(r.residual < 0.001); t.truth(scores[0] > scores[2] && scores[2] > 0);
    t.equal(scores[3], 0.0); t.equal(scores[4], 0.0);
    t.truth(abs(scores[0] + scores[1] + scores[2] - 1.0) < 0.000001);
    let empty = g.diffuse(4, scores); t.equal(empty.residual, 0.0); t.equal(scores[4], 1.0); t.equal(scores[0], 0.0);
}

fn test_unavoidable_nodes(t: Test&) {
    var g = profiling::Graph {}; g.table(72); g.relation(0, 0, 0);
    for i in 69 { g.add(i, i + 1, 0); }
    // Longer detour avoids node 65, but there is no way round node 64.
    g.add(64, 70, 0); g.add(70, 71, 0); g.add(71, 66, 0); g.add(71, 64, 0);
    let path, ok = g.witness(0, 69); t.truth(ok);
    let mandatory = g.unavoidable(0, 69, path);
    t.equal(mandatory.len, 68);
    for m, i in mandatory { t.equal(m, i != 64); }
    let single, found = g.witness(0, 1); let none = g.unavoidable(0, 1, single);
    t.equal(none.len, 0);
}
