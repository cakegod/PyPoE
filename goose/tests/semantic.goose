import std;
import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";

fn test_decimal_oracle(t: Test&) {
    fn check(rule: u8[:], lo: i64, hi: i64, expected: u8[:], quality: bool = false) {
        var out: u8[>..] = [];
        t.truth(profiling::oracle(out, "{0}%", rule, lo, hi, quality));
        t.equal(out, expected);
    }
    check("negate 1", -10, -5, "(10-5)%");
    check("divide_by_one_hundred 1", -152, -200, "-(1.52-2)%");
    check("milliseconds_to_seconds_2dp 1", 1005, 2000, "(1.01-2.00)%");
    check("per_minute_to_per_second 1", 66, 66, "1.1%");
    check("", 0, 1500, "(0-30)%", true);
    var out: u8[>..] = [];
    t.is_false(profiling::oracle(out, "{0}", "unknown 1", 1, 2, false));
    t.is_false(profiling::oracle(out, "{1}", "", 1, 2, false));
}

fn test_damage_range(t: Test&) {
    var out: u8[>..] = [];
    t.truth(profiling::damage_range(out, "Deals {0} to {1} Fire Damage", [16, 24], [266, 399]));
    t.equal(out, "Deals (16-266) to (24-399) Fire Damage");
    t.is_false(profiling::damage_range(out, "{1} / {0}", [1, 2], [3, 4]));
}

fn test_thaumaturgy(t: Test&) {
    t.truth(profiling::matches_skill(profiling::QualityRow { "id=SparkPlayer", "" }, profiling::QualityRow { "Spark", "", "SparkPlayer" }));
    t.equal(profiling::visible_quality("(0—3)% [[Damage|Damage]]<br />More"), "(0-3)% damage<br>more");
    t.truth(profiling::visible_quality("(0—3)%") != profiling::visible_quality("(0-2)%"));
    t.equal(profiling::quality_title("{{sl|Load Ice Shards|name=Ice Shards}}"), "Load Ice Shards");
    t.equal(profiling::quality_title("{{sl|Arc}}"), "Arc");
    t.equal(profiling::quality_target(0, 7, [9, 12]), 7);
    t.equal(profiling::quality_target(2, 7, [9, 12]), 12);
    t.equal(profiling::quality_target(3, 7, [9, 12]), -1);
    t.equal(profiling::quality_target(-1, 7, [9, 12]), -1);
}

fn test_thaumaturgy_table(t: Test&) {
    let source = "! Skill !! Quality effect\n|-\n| {{sl|Load Ice Shards|name=Ice Shards}} || (0—3)%\n|-\n| {{sl|Old}} || Old\n|}\n==Version history==";
    var rows: profiling::QualityRow[>..] = [];
    rows.push(profiling::QualityRow { "Ice Shards", "(0-2)%" });
    rows.push(profiling::QualityRow { "Ice Shards", "(0-2)%" });
    var table = str(""); var diff = str("");
    t.truth(profiling::quality_table(rows, source, table, diff));
    t.equal(table, "{| class=\"wikitable sortable expandable responsive-table\"\n! Skill !! Quality effect\n|-\n| {{sl|Load Ice Shards|name=Ice Shards}} || (0-2)%\n|}\n");
    t.truth(find(diff, "review\tIce Shards") >= 0 && find(diff, "wiki_only\tOld") >= 0);
    rows.push(profiling::QualityRow { "Ice Shards", "other" });
    t.is_false(profiling::quality_table(rows, source, table, diff));
    t.is_false(profiling::quality_table(rows, "no table", table, diff));
}

fn test_wiki_snapshot(t: Test&) {
    var result = str("");
    let sample = "{\"query\":{\"pages\":[{\"ns\":0,\"title\":\"Arc\",\"revisions\":[{\"revid\":42,\"slots\":{\"main\":{\"content\":\"{{Item\\n|metadata_id = Metadata/Items/Gem/Arc\\n}}\"}}}]}]}}";
    t.truth(profiling::wiki_snapshot(sample) { title, revision, text => format(result, title, revision, profiling::wiki_metadata(text)); });
    t.equal(result, "Arc42Metadata/Items/Gem/Arc");
    t.is_false(profiling::wiki_snapshot("{\"error\":{}}") { title, revision, text => });
    // Existing callers intentionally hide non-main-namespace content.
    let mixed = "{\"query\":{\"pages\":[{\"ns\":10,\"title\":\"Template:Item\",\"revisions\":[{\"revid\":43,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"text\"}}}]}]}}";
    var older = str(""); var complete = str("");
    t.truth(profiling::wiki_snapshot(mixed) { title, revision, text => format(older, title, revision, text); });
    t.equal(older, "Template:Item0");
    t.truth(profiling::wiki_snapshot_pages(mixed, true) { title, ns, revision, model, text => format(complete, title, ns, revision, model, text); });
    t.equal(complete, "Template:Item1043wikitexttext");
    t.is_false(profiling::wiki_snapshot_pages(sample, true) { title, ns, revision, model, text => });
    let missing = "{\"query\":{\"pages\":[{\"ns\":0,\"title\":\"Arc\",\"missing\":true}]}}";
    t.is_false(profiling::wiki_snapshot_pages(missing, true) { title, ns, revision, model, text => });
    t.equal(profiling::wiki_metadata("|metadata_id=Metadata/Items/A\n|base_item_id=Metadata/Items/B"), "");
}

fn test_availability(t: Test&) {
    t.truth(profiling::renamed_ammo("Galvanic Shards", "ShockburstShardsAmmoPlayer"));
    t.is_false(profiling::renamed_ammo("Galvanic Shards", "GalvanicRoundsAmmoPlayer"));
    t.equal(profiling::availability(true, 5, 2, true), "internal");
    t.equal(profiling::availability(false, 5, 2, true), "crafting+passive");
    t.equal(profiling::availability(false, 5, 0, true), "passive");
    t.equal(profiling::availability(false, 0, 3, false), "unresolved");
    t.equal(profiling::availability(false, 5, 3, false), "crafting");
    let source = "{{Passive skill\n|id=Notable\n|name=Example\n|ascendancy_class=Class\n|granted_skill=SkillPlayer\n|stat_text=Grants Skill: [[Skill]]<br>Extra\n}}\n\n{{Passive skill\n|id=Gate\n|name=Advanced Thaumaturgy\n|stat1_id=ascendancy_gemling_enable_thaumaturgy_quality_stats\n|stat1_value=1\n}}\n";
    var result = profiling::PassiveEvidence {};
    t.truth(result.collect_passives(source));
    t.equal(result.gate, "Gate");
    t.truth(result.grants.contains("SkillPlayer"));
    t.truth(find(result.table, "[[Class]] || [[Example]] || [[Skill]]") >= 0);
    var bad = profiling::PassiveEvidence {};
    t.is_false(bad.collect_passives("{{Passive skill\n|id=Gate\n|stat1_id=ascendancy_gemling_enable_thaumaturgy_quality_stats\n|stat1_value=0\n}}\n"));
}

fn test_skill_sources(t: Test&) {
    var graph = profiling::SkillSources {};
    let mods = "{{Mod\n|id=Grant\n|granted_skill=Alpha, Beta\n}}\n\n{{Mod\n|id=Loose\n|granted_skill=Gamma\n}}\n";
    let items = "{{Item\n|name=Example\n|metadata_id=Metadata/Items/Base\n|implicit1=Grant\n}}\n";
    t.truth(graph.read_sources(mods, items));
    t.equal(graph.source_kind("Alpha"), "item implicit");
    t.equal(graph.source_kind("Beta"), "item implicit");
    t.equal(graph.source_kind("Gamma"), "modifier only");
    t.equal(graph.source_kind("Delta"), "unresolved");
    t.truth(find(graph.table, "[[Example]] || {{sl|id=Beta}}") >= 0);
}

fn test_command_timing_evidence(t: Test&) {
    var graph = profiling::SkillSources {};
    graph.related_skill("gem#variant", "FireRuneFireDjinn", "minion command", 400, 1000);
    t.equal(graph.edges[..], "FireRuneFireDjinn\tminion command\tgem#variant\tprimary cast 400 ms; commanded effect 1000 ms\n");
    t.equal(graph.source_kind("FireRuneFireDjinn"), "linked effect");
}

fn test_monster_links(t: Test&) {
    var rows = str("");
    t.truth(profiling::monster_link(rows, "monster", "boss", "area", "WorldAreas"));
    t.is_false(profiling::monster_link(rows, "", "boss", "area", "WorldAreas"));
    t.is_false(profiling::monster_link(rows, "monster", "spectre override", "", "SpectreOverrides"));
    t.truth(profiling::monster_link(rows, "monster", "weighted pack", "NULL", "pack"));
    t.equal(rows[..], "monster\tboss\tarea\tWorldAreas\n");
}

fn test_spectre_difference(t: Test&) {
    var out = str("");
    profiling::spectre_diff(out, "skills", "a,b", "b,c");
    profiling::spectre_diff(out, "life", "100", "100");
    t.equal(out[..], "skills: a,b -> b,c; ");
    var text = str("");
    t.truth(profiling::oracle(text, "{0}%", "", 0, 1500, true, true));
    t.equal(text[..], "(1.5-30)%");
}

fn test_spectre_skills(t: Test&) {
    t.equal(profiling::spectre_skills("a,b", "b,a"), "Order only");
    t.equal(profiling::spectre_skills("a,b", "b,c"), "Changed");
    t.equal(profiling::spectre_skills("a,b", "a,b"), "Same");
}

fn test_spectre_skill_delta(t: Test&) {
    var result = str("");
    profiling::extra_skills(result, "a@10,b@20,a@10,c@30", "b@20,a@10");
    t.equal(result[..], "a@10, c@30");
    result.clear();
    profiling::extra_skills(result, "b@20,a@10", "a@10,b@20");
    t.equal(result[..], "");
    profiling::extra_skills(result, "", "a@10");
    t.equal(result[..], "");
    profiling::extra_skills(result, "a@10", "");
    t.equal(result[..], "a@10");
}

fn test_monster_areas(t: Test&) {
    var index = profiling::MonsterAreas {};
    index.start(4);
    index.record(2, 1, "boss"); index.record(3, 5, "pack");
    index.record(2, 1, "pack"); index.record(2, 7, "pack");
    var result = str("");
    var marks: i64[>..] = []; marks.resize(8, -1);
    for report in 2 {
        result.clear();
        index.each_area(2, report, marks) { area, kind, first => format(result, area, ":", kind, ":", first, ";"); };
        t.equal(result[..], "1:boss:true;1:pack:false;7:pack:true;");
    }
    index.each_area(0, 2, marks) { area, kind, first => t.fail("unrelated area"); };
}

fn test_fact_snapshot_order(t: Test&) {
    let link = "Skill:B\tuses\tSkill:A";
    let rows = str("\nSkill:A\tname\t=Arc\n", link, "\n\n", link, "\nSkill:A\tuses\tSkill:A\nSkill:C\tname\t=isolated");
    var g = profiling::Graph {}; var s = profiling::Snapshot { g };
    t.truth(s.load_facts(rows));
    t.equal(s.records.len, 4); t.equal(s.names.len, 3); t.equal(s.names[2], "Skill:C");
    let count = s.counts.get(link); guard count else { t.fail("missing repeated link"); return; }
    t.equal(count, 2);
    var edges = str("");
    g.each(0, true) { e => format(edges, e.src, ":", e.dst, "@", e.element, ";"); };
    t.equal(edges[..], "0:0@2;1:0@1;");
    t.equal(g.heads[2].incoming, -1); t.equal(g.heads[2].outgoing, -1);
}

fn test_fact_index_growth_and_overlay(t: Test&) {
    // These are actual pairs of equal 31-bit hash tags in Goose v2026.6.
    let a = "Skill:Collision1978"; let b = "Skill:Collision2527";
    let x = "Skill:Collision93428\tname\t=x"; let y = "Skill:Collision93932\tname\t=x";
    var before = str(a, "\tlink\t", b, "\n", x, "\n", y, "\n");
    for i in 4096 { format(before, "Skill:X", i, "\tlink\t", a, "\n"); }
    // The overlay both introduces a node and repeats two existing facts. It
    // must work when the original has no trailing newline, too.
    let overlay = str(x, "\n", a, "\tlink\t", b, "\nArticle:Overlay\tdraft\t", b);
    before.pop();
    var g = profiling::Graph {}; var s = profiling::Snapshot { g };
    t.truth(s.load_facts(before, overlay));
    let aa = s.nodes.get(a); guard aa else { t.fail(a); return; }
    let bb = s.nodes.get(b); guard bb else { t.fail(b); return; }
    t.equal(aa, 0); t.equal(bb, 1);
    let count = s.counts.get(x); guard count else { t.fail(x); return; }
    let single = s.counts.get(y); guard single else { t.fail(y); return; }
    t.equal(count, 2); t.equal(single, 1);
    t.is_false(s.nodes.contains("Skill:Collision2528")); t.is_false(s.counts.contains("Skill:Collision93932\tname\t=y"));
    t.equal(s.records.len, 4100); t.equal(s.records[4099], "Article:Overlay\tdraft\tSkill:Collision2527");
    for i in 4096 {
        let name = str("Skill:X", i);
        let id = s.nodes.get(name); guard id else { t.fail(name); return; }
        t.equal(id, i + 4);
    }
    let all = str(before, "\n", overlay);
    var h = profiling::Graph {}; var other = profiling::Snapshot { h };
    t.truth(other.load_facts(all)); t.equal(s.names.len, other.names.len); t.equal(s.records.len, other.records.len);
    for value, i in s.names { t.equal(value, other.names[i]); }
    for value, i in s.records { t.equal(value, other.records[i]); }
    t.truth(g.edges[..] == h.edges[..]);
    var delta = str(""); var impact = str("");
    s.differences(other, "removed", delta, impact); other.differences(s, "added", delta, impact);
    t.equal(delta[..], ""); t.equal(impact[..], "");
}

fn test_fact_article_predecessors(t: Test&) {
    let common = "Article:A\tdraft\tGem:Main\nArticle:Seed\tdraft\tGem:Main\nGem:Main\tprimary\tSkill:X\nGem:Main\tadditional effect\tSkill:Y\n";
    let before = str(common, "Skill:X\tvalue\t=old\nSkill:Y\tvalue\t=old\nArticle:Seed\thold\t=old\nGem:Main\tname\t=old");
    let after = str(common, "Skill:Y\tvalue\t=new\nSkill:X\tvalue\t=new\nArticle:Seed\thold\t=new\nGem:Main\tname\t=new");
    var a = profiling::Graph {}; var b = profiling::Graph {};
    var old = profiling::Snapshot { a }; var now = profiling::Snapshot { b };
    t.truth(old.load_facts(before)); t.truth(now.load_facts(after));
    var previous = profiling::Paths {}; var current = profiling::Paths {};
    var delta = str(""); var impact = str("");
    old.differences(now, "removed", delta, impact, previous); now.differences(old, "added", delta, impact, current);
    let articles = "header\nA\t1\tA#A\thold\nSeed\t2\tS#S\thold\nA\t1\tA#A\thold\nMissing\t3\tM#M\t";
    var report = str("");
    profiling::article_paths(articles, old, now, previous, current, "", 0, report);
    let line = "A\t1\thold\tGem:Main → Skill:X\tGem:Main → Skill:Y\t0\tNot checked\t\n";
    t.equal(report[..], str("article\trevision\thold\tprevious_path\tcurrent_path\tnotes_revision\tname_evidence\tfirst_mention\n", line, line));
    // Reused arrays must not preserve stale predecessors, absent articles
    // must not require cached paths, and changed seeds remain excluded.
    old.differences(old, "removed", delta, impact, previous);
    now.differences(now, "added", delta, impact, current);
    report.clear();
    profiling::article_paths(articles, old, now, previous, current, "", 0, report);
    t.equal(report[..], "article\trevision\thold\tprevious_path\tcurrent_path\tnotes_revision\tname_evidence\tfirst_mention\n");
    report.clear(); profiling::article_paths("", old, now, previous, current, "", 0, report);
    t.equal(report[..], "article\trevision\thold\tprevious_path\tcurrent_path\tnotes_revision\tname_evidence\tfirst_mention\n");
}
