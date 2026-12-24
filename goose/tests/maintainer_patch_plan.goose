import game from "../game";
import profiling from "../profiling";
import source from "../source";
import maintainer from "../maintainer";
import testing from "../../tools/vendor/goose-test/testing";
import std;
import json;

fn test_plan_empty(t: Test&) {
    let facts = "Skill:X\tname\t=X\n";
    var result = str("");
    t.truth(maintainer::plan_patch(facts, facts, "", "", 10, result));
    t.truth(find(result, "\"changed_facts\":[]") >= 0);
    t.truth(find(result, "\"review_candidates\":[]") >= 0);
    t.truth(find(result, "\"complete\":true") >= 0);
}

fn test_plan_patch_witnesses(t: Test&) {
    let old = "Passive:Shaper\tname\t=Shaper of Winter\nPassive:Shaper\tgrants\tSkill:Old\nSkill:Old\tstat\t=7\nPassive:Shaper\tname\t=Shaper of Winter\n";
    let now = "Passive:Shaper\tname\t=Shaper of Storms\nPassive:Shaper\tgrants\tSkill:New\nSkill:New\tstat\t=8\n";
    let wiki = "Page:Shaper\tgame identity\tPassive:Shaper\nPage:Old skill\tgame identity\tSkill:Old\nPage:New skill\tgame identity\tSkill:New\nCargoField:passives.name\treads\tPage:Shaper\nCargoTable:passives\tcontains\tCargoField:passives.name\nPage:Overview\tlinks\tPage:Shaper\nPage:Shaper\trevision\t=55\n";
    let evidence = "Page:Shaper\tgame identity\tPassive:Shaper\tShaper\t55\t7\tdirect\nPage:Old skill\tgame identity\tSkill:Old\tOld skill\t56\t3\tdirect\nPage:New skill\tgame identity\tSkill:New\tNew skill\t57\t3\tdirect\nCargoField:passives.name\treads\tPage:Shaper\tTemplate:Passive\t11\t8\tdirect\nPage:Overview\tlinks\tPage:Shaper\tOverview\t12\t3\tcandidate\nPage:Shaper\trevision\t=55\tShaper\t55\t0\tdirect\n";
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, evidence, 20, result));
    t.truth(find(result, "\"side\":\"removed\",\"count\":2,\"source\":\"Passive:Shaper\",\"relation\":\"name\",\"target\":\"=Shaper of Winter\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"count\":1,\"source\":\"Passive:Shaper\",\"relation\":\"name\",\"target\":\"=Shaper of Storms\"") >= 0);
    t.truth(find(result, "\"change_counts\":{\"removed_records\":3,\"removed_occurrences\":4,\"added_records\":3,\"added_occurrences\":3}") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Shaper\",\"changed_source\":\"Passive:Shaper\",\"hops\":1,\"confidence\":\"direct\"") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"CargoTable:passives\",\"changed_source\":\"Passive:Shaper\",\"hops\":3,\"confidence\":\"candidate\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"CargoField:passives.name\",\"changed_source\":\"Passive:Shaper\",\"hops\":2,\"confidence\":\"candidate\"") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Old skill\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:Old skill\"") < 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:New skill\"") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:New skill\"") < 0);
    t.truth(find(result, "\"revision\":55,\"line\":7") >= 0);
    t.truth(find(result, "\"total\":10,\"emitted\":10,\"withheld_by_limit\":0,\"withheld_by_depth\":0,\"complete\":true") >= 0);
    var nodes: json::Node[>..] = []; var decoded = str(""); let root, err = json::parse(result, nodes, decoded);
    t.truth(root && err.len == 0);
}

fn test_plan_deleted_link_is_not_cross_side(t: Test&) {
    let old = "Stat:Root\tvalue\t=before\nSkill:Removed\tdepends\tStat:Root\nSkill:Removed\tname\t=Removed\nSkill:Added\tname\t=Added\n";
    let now = "Stat:Root\tvalue\t=after\nSkill:Added\tdepends\tStat:Root\nSkill:Removed\tname\t=Removed\nSkill:Added\tname\t=Added\n";
    // A changed source can itself seed a witness, but neither side may see
    // dependency edges from the other graph.
    let wiki = "Page:Removed\tgame identity\tSkill:Removed\nPage:Added\tgame identity\tSkill:Added\nPage:Indirect old\tlinks\tPage:Removed\n";
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, "", 10, result));
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Removed\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:Removed\"") < 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:Added\"") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Added\"") < 0);
    t.truth(find(result, "\"confidence\":\"direct\"") < 0);
}

fn test_plan_hold_and_limit(t: Test&) {
    let old = "Skill:A\tvalue\t=1\nSkill:B\tvalue\t=1\n";
    let now = "Skill:A\tvalue\t=2\nSkill:B\tvalue\t=1\n";
    let wiki = "Page:Ambiguous\tgame identity\tSkill:A\nPage:Ambiguous\tgame identity\tSkill:B\nPage:Held\tgame identity\tSkill:A\nPage:Held\tgame identity unresolved\t=variant missing\nPage:Linked\tlink\tSkill:A\nPage:Lost\tgame identity\tSkill:A\n";
    let evidence = "Page:Ambiguous\tgame identity\tSkill:A\tAmbiguous\t4\t2\tdirect\nPage:Ambiguous\tgame identity\tSkill:B\tAmbiguous\t4\t3\tdirect\nPage:Held\tgame identity\tSkill:A\tHeld\t5\t2\tcandidate\nPage:Held\tgame identity unresolved\t=variant missing\tHeld\t5\t2\tunresolved\nPage:Linked\tlink\tSkill:A\tLinked\t6\t3\tdirect\n";
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, evidence, 2, result));
    t.truth(find(result, "\"total\":8,\"emitted\":2,\"withheld_by_limit\":6,\"withheld_by_depth\":0,\"complete\":false") >= 0);
    t.truth(find(result, "\"entity\":\"Page:Ambiguous\",\"changed_source\":\"Skill:A\",\"hops\":1,\"confidence\":\"unresolved\"") >= 0);
    t.truth(find(result, "\"entity\":\"Page:Held\",\"changed_source\":\"Skill:A\",\"hops\":1,\"confidence\":\"unresolved\"") >= 0);
    t.truth(find(result, "\"wiki_holds\":[{\"source\":\"Page:Held\",\"relation\":\"game identity unresolved\",\"target\":\"=variant missing\"") >= 0);
    result.clear();
    t.truth(maintainer::plan_patch(old, now, wiki, evidence, 10, result));
    t.truth(find(result, "\"entity\":\"Page:Linked\",\"changed_source\":\"Skill:A\",\"hops\":1,\"confidence\":\"candidate\"") >= 0);
    t.truth(find(result, "\"entity\":\"Page:Lost\",\"changed_source\":\"Skill:A\",\"hops\":1,\"confidence\":\"candidate\"") >= 0);
}

fn test_plan_path_depth_and_invalid_inputs(t: Test&) {
    let old = "Skill:A\tvalue\t=1\n"; let now = "Skill:A\tvalue\t=2\n";
    var wiki = str("Page:P0\tgame identity\tSkill:A\n");
    for i in 12 { format(wiki, "Page:P", i+1, "\tlink\tPage:P", i, "\n"); }
    wiki.append("Page:P0\tlink\tPage:P12\n");
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, "", 100, result));
    t.truth(find(result, "\"total\":26,\"emitted\":24,\"withheld_by_limit\":0,\"withheld_by_depth\":2,\"complete\":false") >= 0);
    result.clear(); result.append("unchanged");
    for malformed in ["", "Skill:A\tvalue\t=1", "Skill:A\tvalue\n", "Skill:A\tvalue\t=1\textra\n", "Page:F\trevision\t=1\n"] {
        t.truth(!maintainer::plan_patch(malformed, now, "", "", 2, result));
        t.equal(result[..], "unchanged");
    }
    let page = "Page:P\trevision\t=42\n";
    for bad in ["Page:P\trevision\t=42\tP\t42\t-1\tdirect\n", "Page:P\trevision\t=42\tP\t41\t0\tdirect\n", "Page:Q\trevision\t=42\tP\t42\t0\tdirect\n", "Page:P\trevision\t=42\tP\t42\t0\tuntrusted\n", "Page:P\trevision\t=42\tP\t42\t0\tdirect"] {
        t.truth(!maintainer::plan_patch(old, now, page, bad, 2, result));
        t.equal(result[..], "unchanged");
    }
    t.truth(!maintainer::plan_patch(old, now, "Page:P\tgame identity\tSkill:A\n", "Page:P\tgame identity\tSkill:A\tP\t42\t0\tdirect\n", 2, result));
    result.clear(); t.truth(maintainer::plan_patch(old, old, page, "Page:P\trevision\t=42\tP\t42\t0\tdirect\n", 2, result));
    t.truth(find(result, "\"changed_facts\":[]") >= 0);
}

fn test_plan_conflicting_revision_and_direct_witness(t: Test&) {
    let old = "Stat:Core\tvalue\t=old\" value\nSkill:Impact\tuses\tStat:Core\nSkill:Peer\tname\t=Old\n";
    let now = "Stat:Core\tvalue\t=new é\nSkill:Impact\tuses\tStat:Core\nSkill:Peer\tname\t=New\n";
    let wiki = "Page:Indirect\tgame identity\tSkill:Impact\nPage:Mixed\tlink\tStat:Core\nPage:Mixed\tgame dependency skill_id\tSkill:Peer\nPage:Mixed\trevision\t=6\nPage:Conflict\tgame identity\tSkill:Peer\nPage:Conflict\trevision\t=41\n";
    let evidence = "Page:Indirect\tgame identity\tSkill:Impact\tIndirect\t5\t2\tdirect\nPage:Mixed\tlink\tStat:Core\tMixed\t6\t3\tdirect\nPage:Mixed\tgame dependency skill_id\tSkill:Peer\tMixed\t6\t4\tdirect\nPage:Mixed\trevision\t=6\tMixed\t6\t0\tdirect\nPage:Conflict\tgame identity\tSkill:Peer\tConflict\t42\t4\tdirect\nPage:Conflict\trevision\t=41\tConflict\t41\t0\tdirect\n";
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, evidence, 12, result));
    t.truth(find(result, "\"entity\":\"Page:Mixed\",\"changed_source\":\"Skill:Peer\",\"hops\":1,\"confidence\":\"direct\"") >= 0);
    t.truth(find(result, "\"relationship\":\"explicit_dependency\",\"page_revision\":6") >= 0);
    t.truth(find(result, "\"entity\":\"Page:Conflict\",\"changed_source\":\"Skill:Peer\",\"hops\":1,\"confidence\":\"unresolved\"") >= 0);
    t.truth(find(result, "\"page_revision\":null,\"page_revision_conflict\":true") >= 0);
    for side in ["old", "new"] { t.truth(find(result, str("\"source\":\"Skill:Impact\",\"relation\":\"uses\",\"target\":\"Stat:Core\",\"game_snapshot\":\"", side, "\"")) >= 0); }
    t.truth(find(result, "\"entity\":\"Page:Indirect\",\"changed_source\":\"Stat:Core\",\"hops\":2,\"confidence\":\"candidate\"") >= 0);
    var nodes: json::Node[>..] = []; var decoded = str(""); let document, err = json::parse(result, nodes, decoded);
    t.truth(document && err.len == 0);

    // Reordering input facts doesn't change selected roots or witness
    // triples. The evidence stream is independent of the graph row order.
    let reordered = "Skill:Peer\tname\t=Old\nSkill:Impact\tuses\tStat:Core\nStat:Core\tvalue\t=old\" value\n";
    var again = str(""); t.truth(maintainer::plan_patch(reordered, now, wiki, evidence, 12, again));
    t.equal(again[..], result[..]);
}

fn test_plan_unverified_revision_and_wiki_only_game_nodes(t: Test&) {
    let old = "Skill:A\tvalue\t=1\n"; let now = "Skill:A\tvalue\t=2\n";
    let link = "Page:P\tgame identity\tSkill:A\n";
    let direct = "Page:P\tgame identity\tSkill:A\tP\t42\t7\tdirect\n";
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, link, direct, 5, result));
    t.truth(find(result, "\"confidence\":\"candidate\"") >= 0);
    t.truth(find(result, "\"page_revision\":null,\"observed_revision\":42,\"page_revision_unconfirmed\":true") >= 0);
    result.clear();
    for revision in ["41", "42"] {
        var checked = str("");
        let wiki = str(link, "Page:P\trevision\t=", revision, "\n");
        t.truth(maintainer::plan_patch(old, now, wiki, direct, 5, checked));
        t.truth(find(checked, "\"confidence\":\"unresolved\"") >= 0);
        t.truth(find(checked, "\"page_revision\":null") >= 0);
        t.truth(find(checked, "\"page_revision_unverified\":true") >= 0);
        t.equal(find(checked, "\"page_revision_conflict\":true") >= 0, revision == "41");
        t.truth(find(checked, "\"hold_evidence\":[") >= 0);
    }
    for fact in ["Page:P\trevision\t=no\n", "Page:P\trevision\t=0\n", "Page:P\trevision\t=042\n", "Page:P\trevision\tSkill:A\n"] {
        t.truth(!maintainer::plan_patch(old, now, fact, "", 5, result));
        t.equal(result.len, 0);
    }
    let wiki = str(link, "Page:P\trevision\t=42\n");
    for certainty in ["candidate", "unresolved"] {
        let weak = str(direct, "Page:P\trevision\t=42\tP\t42\t0\t", certainty, "\n");
        t.truth(!maintainer::plan_patch(old, now, wiki, weak, 5, result));
    }
    let metadata = str(direct, "Page:P\trevision\t=42\tP\t42\t0\tdirect\n");
    t.truth(maintainer::plan_patch(old, now, wiki, metadata, 5, result));
    t.truth(find(result, "\"confidence\":\"direct\"") >= 0);
    t.truth(find(result, "\"page_revision\":42") >= 0);
    result.clear();
    for kind in ["Page", "CargoTable", "CargoField", "CSSClass", "CSSId", "ResourceLoader", "Article"] {
        let src = str(kind, ":X\tname\t=x\n"); let dst = str("Skill:A\tdepends\t", kind, ":X\n");
        t.truth(!maintainer::plan_patch(src, now, "", "", 5, result));
        t.truth(!maintainer::plan_patch(old, dst, "", "", 5, result));
    }
    t.equal(result.len, 0);
    t.truth(maintainer::plan_patch("Skill:A\tvalue\t=Page:X\n", now, "", "", 5, result));
}
