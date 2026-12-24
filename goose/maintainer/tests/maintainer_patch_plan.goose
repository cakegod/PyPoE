import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import maintainer from "..";
import testing from "../../../tools/vendor/goose-test/testing";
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
    for i in 12 { format(wiki, "Page:P", i + 1, "\tlink\tPage:P", i, "\n"); }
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

fn test_plan_relationship_target_review(t: Test&) {
    let common = "Skill:Old\tname\t=Old\nSkill:New\tname\t=New\nModifier:Grant\tname\t=Grant\nItem:Peer\tother_use\tSkill:Old\nStat:Stable\tvalue\t=Unchanged\nSkill:Ability\tname\t=Ability\n";
    let old = str(common, "Modifier:Grant\tgrants\tSkill:Old\nSkill:Ability\tstat\tStat:Stable\n");
    let now = str(common, "Modifier:Grant\tgrants\tSkill:New\n");
    let wiki = "Page:Old skill\tgame identity\tSkill:Old\nPage:Old skill\trevision\t=7\nPage:New skill\tgame identity\tSkill:New\nPage:New skill\trevision\t=8\nPage:Modifier grant\tgame identity\tModifier:Grant\nPage:Indirect old\tlinks\tPage:Old skill\nPage:Peer\tgame identity\tItem:Peer\nPage:Generic\tlinks\tSkill:Old\nPage:Unrelated stat\tgame identity\tStat:Stable\n";
    let evidence = "Page:Old skill\tgame identity\tSkill:Old\tOld skill\t7\t2\tdirect\nPage:Old skill\trevision\t=7\tOld skill\t7\t0\tdirect\nPage:New skill\tgame identity\tSkill:New\tNew skill\t8\t3\tdirect\nPage:New skill\trevision\t=8\tNew skill\t8\t0\tdirect\n";
    var result = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, evidence, 12, result));
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Old skill\",\"changed_source\":\"Modifier:Grant\",\"hops\":1,\"confidence\":\"candidate\",\"reason\":\"relationship_target_review\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:New skill\",\"changed_source\":\"Modifier:Grant\",\"hops\":1,\"confidence\":\"candidate\",\"reason\":\"relationship_target_review\"") >= 0);
    t.truth(find(result, "\"impact_seed\":\"Skill:Old\",\"trigger\":{\"count\":1,\"source\":\"Modifier:Grant\",\"relation\":\"grants\",\"target\":\"Skill:Old\",\"game_snapshot\":\"old\"}") >= 0);
    t.truth(find(result, "\"impact_seed\":\"Skill:New\",\"trigger\":{\"count\":1,\"source\":\"Modifier:Grant\",\"relation\":\"grants\",\"target\":\"Skill:New\",\"game_snapshot\":\"new\"}") >= 0);
    for none in ["Page:Peer", "Page:Indirect old", "Page:Generic", "Page:Unrelated stat"] { t.truth(find(result, none) < 0); }
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:New skill\"") < 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:Old skill\"") < 0);
    t.truth(find(result, "\"total\":4,\"emitted\":4") >= 0);
    var small = str("");
    t.truth(maintainer::plan_patch(old, now, wiki, evidence, 1, small));
    t.truth(find(small, "\"total\":4,\"emitted\":1,\"withheld_by_limit\":3") >= 0);
}

fn test_plan_recipient_pairs_and_guards(t: Test&) {
    for pair in [
        "Passive:P\tgrants\tSkill:X", "Modifier:M\tgrants\tSkill:X", "Gem:G\tprimary\tSkill:X",
        "Gem:G\tadditional effect\tSkill:X", "Gem:G\tminion command\tSkill:X", "Monster:M\tuses\tSkill:X",
        "Monster:M\tspectre\tMonster:X", "Item:I\timplicit\tModifier:X", "Item:I\tvariant\tGem:X",
        "Recipe:R\treward\tItem:X", "Area:A\tboss\tMonster:X", "Area:A\tweighted pack\tMonster:X",
    ] {
        let src, role, target, valid = maintainer::plan_triple(pair);
        t.truth(valid && maintainer::plan_recipient(src, role, target));
        let old = str(target, "\tname\t=Stable\n", pair, "\n");
        let now = str(target, "\tname\t=Stable\n"); let wiki = str("Page:Target\tgame identity\t", target, "\n");
        var result = str(""); t.truth(maintainer::plan_patch(old, now, wiki, "", 10, result));
        t.truth(find(result, "\"entity\":\"Page:Target\"") >= 0);
        t.truth(find(result, "\"reason\":\"relationship_target_review\"") >= 0);
        t.truth(find(result, "\"total\":1,\"emitted\":1") >= 0);
    }
    for pair in ["Skill:S\tprimary\tStatSet:X", "Skill:S\tgrants\tSkill:X", "Item:I\tvariant\tSkill:X", "Recipe:R\treward\tMonster:X"] {
        let src, role, target, valid = maintainer::plan_triple(pair); t.truth(!maintainer::plan_recipient(src, role, target));
    }
    for prefix in ["LuaFunction:", "TemplateParam:"] {
        var result = str("");
        t.truth(!maintainer::plan_patch(str(prefix, "X#f\tname\t=x\n"), "Skill:A\tname\t=A\n", "", "", 1, result));
        t.truth(!maintainer::plan_patch("Skill:A\tname\t=A\n", str("Skill:A\tdepends\t", prefix, "X#f\n"), "", "", 1, result));
        t.equal(result.len, 0);
    }
}

fn test_plan_wiki_structure_change(t: Test&) {
    let old = "Page:Module:M\trevision\t=10\nLuaFunction:Module:M#old\tdeclared_by\tPage:Module:M\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\nPage:Caller\trevision\t=20\nCargoField:skill.old\tin_table\tCargoTable:skill\nPage:Reader\treads_field\tCargoField:skill.old\nPage:Dynamic\tcall_unresolved\t=old expression\n";
    let now = "Page:Module:M\trevision\t=11\nLuaFunction:Module:M#new\tdeclared_by\tPage:Module:M\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\nPage:Caller\trevision\t=21\nCargoField:skill.new\tin_table\tCargoTable:skill\nPage:Reader\treads_field\tCargoField:skill.old\nPage:New caller\tcalls function\tLuaFunction:Module:M#new\nPage:Dynamic\tcall_unresolved\t=new expression\n";
    let old_evidence = "Page:Module:M\trevision\t=10\tModule:M\t10\t0\tdirect\nLuaFunction:Module:M#old\tdeclared_by\tPage:Module:M\tModule:M\t10\t5\tdirect\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\tCaller\t20\t2\tdirect\nPage:Caller\trevision\t=20\tCaller\t20\t0\tdirect\nPage:Dynamic\tcall_unresolved\t=old expression\tDynamic\t50\t4\tunresolved\n";
    let new_evidence = "Page:Module:M\trevision\t=11\tModule:M\t11\t0\tdirect\nLuaFunction:Module:M#new\tdeclared_by\tPage:Module:M\tModule:M\t11\t6\tdirect\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\tCaller\t21\t3\tdirect\nPage:Caller\trevision\t=21\tCaller\t21\t0\tdirect\nPage:Dynamic\tcall_unresolved\t=new expression\tDynamic\t51\t5\tunresolved\n";
    var result = str(""); t.truth(maintainer::plan_wiki_change(old, old_evidence, now, new_evidence, 30, result));
    t.truth(find(result, "\"scope\":\"wiki_change\"") >= 0);
    t.truth(find(result, "\"removed_records\":3,\"removed_occurrences\":3,\"added_records\":4,\"added_occurrences\":4") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Caller\",\"changed_source\":\"LuaFunction:Module:M#old\",\"hops\":1,\"confidence\":\"direct\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:Caller\"") < 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:New caller\"") < 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:New caller\"") >= 0);
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:Reader\",\"changed_source\":\"CargoField:skill.old\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:Reader\"") < 0);
    t.truth(find(result, "\"entity\":\"Page:Module:M\",\"changed_source\":\"LuaFunction:Module:M#old\",\"hops\":0,\"confidence\":\"candidate\",\"reason\":\"declared_symbol_owner_review\"") >= 0);
    t.truth(find(result, "\"entity\":\"Page:Dynamic\",\"changed_source\":\"Page:Dynamic\",\"hops\":0,\"confidence\":\"unresolved\"") >= 0);
    t.truth(find(result, "\"game_snapshot\"") < 0);
    t.truth(find(result, "\"revision\":10,\"line\":5,\"confidence\":\"direct\"") >= 0);
    t.truth(find(result, "\"revision\":11,\"line\":6,\"confidence\":\"direct\"") >= 0);
    var nodes: json::Node[>..] = []; var decoded = str(""); let document, err = json::parse(result, nodes, decoded); t.truth(document && err.len == 0);
}

fn test_wiki_revision_only_and_limits(t: Test&) {
    let shared = "Page:T\tpasses parameter\tTemplateParam:Template:A#foo\n";
    let old = str(shared, "Page:T\trevision\t=11\n");
    let now = str(shared, "Page:T\trevision\t=12\n");
    let old_e = "Page:T\tpasses parameter\tTemplateParam:Template:A#foo\tT\t11\t1\tdirect\nPage:T\trevision\t=11\tT\t11\t0\tdirect\n";
    let new_e = "Page:T\tpasses parameter\tTemplateParam:Template:A#foo\tT\t12\t2\tdirect\nPage:T\trevision\t=12\tT\t12\t0\tdirect\n";
    var result = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, now, new_e, 10, result));
    t.truth(find(result, "\"changed_facts\":[]") >= 0);
    t.truth(find(result, "\"review_candidates\":[]") >= 0);
    let extra = str(now, "TemplateParam:Template:A#foo\tdeclared_by\tPage:Template:A\n");
    var limited = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, extra, new_e, 0, limited));
    t.truth(find(limited, "\"total\":3,\"emitted\":0,\"withheld_by_limit\":3") >= 0);
    t.truth(find(limited, "\"changed_facts\":[{") >= 0);
}

fn test_wiki_unknown_fact_never_certifies_runtime(t: Test&) {
    let old = "Page:D\trevision\t=9\nPage:D\tcargo_store_unresolved\t=dynamic_old\n";
    let now = "Page:D\trevision\t=10\nPage:D\tcargo_store_unresolved\t=dynamic_new\n";
    let old_e = "Page:D\trevision\t=9\tD\t9\t0\tdirect\nPage:D\tcargo_store_unresolved\t=dynamic_old\tD\t9\t2\tdirect\n";
    let new_e = "Page:D\trevision\t=10\tD\t10\t0\tdirect\nPage:D\tcargo_store_unresolved\t=dynamic_new\tD\t10\t2\tdirect\n";
    var result = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, now, new_e, 2, result));
    t.truth(find(result, "\"edge_confidence\":\"direct\"") < 0);
    t.truth(find(result, "\"confidence\":\"unresolved\",\"reason\":\"held_or_ambiguous_evidence\"") >= 0);
}

fn test_plan_unchanged_acquisition_chain(t: Test&) {
    let common = "Modifier:M\tgrants\tSkill:S\nModifier:M\tgrants\tSkill:S\nModifier:N\tgrants\tSkill:T\nSkill:S\tname\t=Stable S\nSkill:T\tname\t=Stable T\nItem:Peer\timplicit\tModifier:M\nModifier:M\tother\tSkill:Unrelated\nSkill:S\tcycle\tModifier:M\n";
    let old = str(common, "Item:Changed\timplicit\tModifier:M\n");
    let now = str(common, "Item:Changed\timplicit\tModifier:N\n");
    let wiki = "Page:S\tgame identity\tSkill:S\nPage:T\tgame identity\tSkill:T\nPage:M\tgame identity\tModifier:M\nPage:N\tgame identity\tModifier:N\nPage:Peer\tgame identity\tItem:Peer\nPage:Generic\tlinks\tSkill:S\nPage:Unrelated\tgame identity\tSkill:Unrelated\n";
    var result = str(""); t.truth(maintainer::plan_patch(old, now, wiki, "", 12, result));
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:S\",\"changed_source\":\"Item:Changed\",\"hops\":2,\"confidence\":\"candidate\",\"reason\":\"derived_relationship_target_review\"") >= 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:T\",\"changed_source\":\"Item:Changed\",\"hops\":2,\"confidence\":\"candidate\",\"reason\":\"derived_relationship_target_review\"") >= 0);
    t.truth(find(result, "\"impact_seed\":\"Skill:S\",\"trigger\":{\"count\":1,\"source\":\"Item:Changed\",\"relation\":\"implicit\",\"target\":\"Modifier:M\",\"game_snapshot\":\"old\"}") >= 0);
    t.truth(find(result, "\"relationship_proof\":[{\"source\":\"Modifier:M\",\"relation\":\"grants\",\"target\":\"Skill:S\",\"game_snapshot\":\"old\",\"unchanged_across_inputs\":true}]") >= 0);
    t.truth(find(result, "\"relationship_proof\":[{\"source\":\"Modifier:N\",\"relation\":\"grants\",\"target\":\"Skill:T\",\"game_snapshot\":\"new\",\"unchanged_across_inputs\":true}]") >= 0);
    for none in ["Page:Peer", "Page:Generic", "Page:Unrelated"] { t.truth(find(result, none) < 0); }
    t.truth(find(result, "\"side\":\"removed\",\"entity\":\"Page:T\"") < 0);
    t.truth(find(result, "\"side\":\"added\",\"entity\":\"Page:S\"") < 0);
    t.truth(find(result, "\"total\":4,\"emitted\":4") >= 0);
    // Reordering and duplicate occurrences don't change the exact proof.
    let reorder = str("Item:Changed\timplicit\tModifier:M\n", common);
    var again = str(""); t.truth(maintainer::plan_patch(reorder, now, wiki, "", 12, again)); t.equal(again[..], result[..]);
    // A changed grant itself gets its own direct target review, never a
    // mislabeled unchanged support link.
    let changed = "Modifier:M\tgrants\tSkill:T\nSkill:S\tname\t=Stable S\nSkill:T\tname\t=Stable T\nItem:Changed\timplicit\tModifier:N\n";
    var independent = str(""); t.truth(maintainer::plan_patch(old, changed, wiki, "", 12, independent));
    t.truth(find(independent, "\"relationship_proof\":[{\"source\":\"Modifier:M\"") < 0);
}

fn test_plan_recipe_chain_and_held_target(t: Test&) {
    let common = "Item:I\tvariant\tGem:G\nGem:G\tprimary\tSkill:S\nGem:G\tadditional effect\tSkill:T\nSkill:S\tname\t=Stable\nSkill:T\tname\t=Stable extra\n";
    let old = str(common, "Recipe:R\treward\tItem:I\n");
    let now = common;
    let wiki = "Page:I\tgame identity\tItem:I\nPage:G\tgame identity\tGem:G\nPage:S\tgame identity\tSkill:S\nPage:T\tgame identity\tSkill:T\nPage:T\tgame identity unresolved\t=variant ambiguity\n";
    var result = str(""); t.truth(maintainer::plan_patch(old, now, wiki, "", 10, result));
    t.truth(find(result, "\"entity\":\"Page:G\",\"changed_source\":\"Recipe:R\",\"hops\":2") >= 0);
    t.truth(find(result, "\"entity\":\"Page:S\",\"changed_source\":\"Recipe:R\",\"hops\":3,\"confidence\":\"candidate\"") >= 0);
    t.truth(find(result, "\"entity\":\"Page:T\",\"changed_source\":\"Recipe:R\",\"hops\":3,\"confidence\":\"unresolved\",\"reason\":\"derived_relationship_target_review\"") >= 0);
    t.truth(find(result, "\"relationship_proof\":[{\"source\":\"Item:I\",\"relation\":\"variant\",\"target\":\"Gem:G\",\"game_snapshot\":\"old\",\"unchanged_across_inputs\":true},{\"source\":\"Gem:G\",\"relation\":\"primary\",\"target\":\"Skill:S\",\"game_snapshot\":\"old\",\"unchanged_across_inputs\":true}]") >= 0);
    t.truth(find(result, "\"total\":4,\"emitted\":4") >= 0);
    // A supporting edge fabricated in a wiki overlay must not become an
    // actual game proof even if it is present in both combined graphs.
    let game_old = "Recipe:R\treward\tItem:I\nItem:I\tname\t=I\n";
    let game_now = "Item:I\tname\t=I\n";
    let forged = str(wiki, "Item:I\tvariant\tGem:G\nGem:G\tprimary\tSkill:S\n");
    var overlay = str(""); t.truth(maintainer::plan_patch(game_old, game_now, forged, "", 10, overlay));
    t.truth(find(overlay, "\"entity\":\"Page:G\"") < 0);
    t.truth(find(overlay, "\"entity\":\"Page:S\"") < 0);
    t.truth(find(overlay, "\"total\":1,\"emitted\":1") >= 0);
}

fn test_plan_chain_fanout_limit(t: Test&) {
    var facts = str(""); var wiki = str("");
    for i in 66 {
        format(facts, "Modifier:M\tgrants\tSkill:S", i, "\n");
        format(wiki, "Page:P", i, "\tgame identity\tSkill:S", i, "\n");
    }
    let old = str(facts, "Item:I\timplicit\tModifier:M\n");
    var result = str(""); t.truth(maintainer::plan_patch(old, facts, wiki, "", 100, result));
    t.truth(find(result, "\"total\":64,\"emitted\":64") >= 0);
    t.truth(find(result, "\"withheld_chain_edges\":2,\"total_is_lower_bound\":true") >= 0);
    t.truth(find(result, "\"complete\":false") >= 0);
    var capped = str(""); t.truth(maintainer::plan_patch(old, facts, wiki, "", 1, capped));
    t.truth(find(capped, "\"total\":64,\"emitted\":1,\"withheld_by_limit\":63") >= 0);
    t.truth(find(capped, "\"withheld_chain_edges\":2,\"total_is_lower_bound\":true") >= 0);
}

fn test_surviving_removed_wiki_symbol(t: Test&) {
    let old = "Page:Module:M\trevision\t=10\nLuaFunction:Module:M#old\tdeclared_by\tPage:Module:M\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\nPage:Caller\trevision\t=20\n";
    let now = "Page:Module:M\trevision\t=11\nLuaFunction:Module:M#new\tdeclared_by\tPage:Module:M\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\nPage:Caller\trevision\t=21\n";
    let old_e = "Page:Module:M\trevision\t=10\tModule:M\t10\t0\tdirect\nLuaFunction:Module:M#old\tdeclared_by\tPage:Module:M\tModule:M\t10\t5\tdirect\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\tCaller\t20\t2\tdirect\nPage:Caller\trevision\t=20\tCaller\t20\t0\tdirect\n";
    let now_e = "Page:Module:M\trevision\t=11\tModule:M\t11\t0\tdirect\nLuaFunction:Module:M#new\tdeclared_by\tPage:Module:M\tModule:M\t11\t6\tdirect\nPage:Caller\tcalls function\tLuaFunction:Module:M#old\tCaller\t21\t3\tdirect\nPage:Caller\trevision\t=21\tCaller\t21\t0\tdirect\n";
    var result = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, now, now_e, 20, result));
    t.truth(find(result, "\"surviving_reference_reviews\":[{\"reason\":\"still_references_removed_symbol\",\"disposition\":\"review_only\",\"declaration_status\":\"not_observed_in_new_input_not_global_deletion\",\"entity\":\"Page:Caller\",\"symbol\":\"LuaFunction:Module:M#old\",\"confidence\":\"candidate\",\"new_owner_coverage\":\"confirmed_revision\",\"new_owner_revision\":11,\"page_revision\":21") >= 0);
    t.truth(find(result, "\"old_declaration\":{\"source\":\"LuaFunction:Module:M#old\",\"relation\":\"declared_by\",\"target\":\"Page:Module:M\",\"wiki_evidence\":[{\"page\":\"Module:M\",\"revision\":10,\"line\":5") >= 0);
    t.truth(find(result, "\"new_reference\":{\"source\":\"Page:Caller\",\"relation\":\"calls function\",\"target\":\"LuaFunction:Module:M#old\",\"wiki_evidence\":[{\"page\":\"Caller\",\"revision\":21,\"line\":3") >= 0);
    t.truth(find(result, "\"unit\":\"page_symbol_pairs\",\"total\":1,\"emitted\":1,\"withheld_by_limit\":0") >= 0);
    var capped = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, now, now_e, 0, capped));
    t.truth(find(capped, "\"unit\":\"page_symbol_pairs\",\"total\":1,\"emitted\":0,\"withheld_by_limit\":1") >= 0);
    var same = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, old, old_e, 20, same));
    t.truth(find(same, "\"surviving_reference_reviews\":[]") >= 0);
    let relocated = str(now, "LuaFunction:Module:M#old\tdeclared_by\tPage:Module:Other\n");
    var moved = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, relocated, now_e, 20, moved));
    t.truth(find(moved, "\"surviving_reference_reviews\":[]") >= 0);
    let partial = "Page:Caller\tcalls function\tLuaFunction:Module:M#old\nPage:Caller\trevision\t=21\n";
    let partial_e = "Page:Caller\tcalls function\tLuaFunction:Module:M#old\tCaller\t21\t3\tdirect\nPage:Caller\trevision\t=21\tCaller\t21\t0\tdirect\n";
    var unknown = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, partial, partial_e, 20, unknown));
    t.truth(find(unknown, "\"new_owner_coverage\":\"not_observed\",\"new_owner_revision\":null") >= 0);
    let same_owner = str(partial, "Page:Module:M\trevision\t=10\n");
    let same_owner_e = str(partial_e, "Page:Module:M\trevision\t=10\tModule:M\t10\t0\tdirect\n");
    var gap = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, same_owner, same_owner_e, 20, gap));
    t.truth(find(gap, "\"new_owner_coverage\":\"same_revision_observation_gap\"") >= 0);
    t.truth(find(gap, "\"symbol\":\"LuaFunction:Module:M#old\",\"confidence\":\"unresolved\"") >= 0);
    let renamed = "Page:Caller\tcalls function\tLuaFunction:Module:M#new\nPage:Caller\trevision\t=21\n";
    var updated = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, renamed, "", 20, updated));
    t.truth(find(updated, "\"surviving_reference_reviews\":[]") >= 0);
    var weak = str(""); t.truth(maintainer::plan_wiki_change(old, "", partial, partial_e, 20, weak));
    t.truth(find(weak, "\"surviving_reference_reviews\":[]") >= 0);
    t.truth(find(weak, "\"unconfirmed_old_declaration_facts\":1") >= 0);
    var unwitnessed = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, partial, "", 20, unwitnessed));
    t.truth(find(unwitnessed, "\"withheld_by_missing_evidence\":1") >= 0);
    let conflict = str(partial, "Page:Caller\trevision\t=22\n");
    var held = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, conflict, partial_e, 20, held));
    t.truth(find(held, "\"symbol\":\"LuaFunction:Module:M#old\",\"confidence\":\"unresolved\"") >= 0);
}

fn test_surviving_typed_symbol_and_reference_dedup(t: Test&) {
    for symbol in ["TemplateParam:Template:A#foo", "CargoField:Skill.old"] {
        let role = if starts_with(symbol, "TemplateParam:") { "passes parameter" } else { "reads_field" };
        let other_role = if starts_with(symbol, "TemplateParam:") { "uses parameter" } else { "writes_field" };
        let declaration = str(symbol, "\tdeclared_by\tPage:Owner\n");
        let ref = str("Page:Caller\t", role, "\t", symbol, "\n");
        let other = str("Page:Caller\t", other_role, "\t", symbol, "\n");
        let old = str(declaration, ref, other, "Page:Owner\trevision\t=1\nPage:Caller\trevision\t=5\n");
        let now = str(ref, other, "Page:Owner\trevision\t=2\nPage:Caller\trevision\t=6\n");
        let old_e = str(declaration[..declaration.len - 1], "\tOwner\t1\t2\tdirect\nPage:Owner\trevision\t=1\tOwner\t1\t0\tdirect\n");
        let new_e = str(ref[..ref.len - 1], "\tCaller\t6\t3\tdirect\n", other[..other.len - 1], "\tCaller\t6\t4\tdirect\nPage:Caller\trevision\t=6\tCaller\t6\t0\tdirect\nPage:Owner\trevision\t=2\tOwner\t2\t0\tdirect\n");
        var result = str(""); t.truth(maintainer::plan_wiki_change(old, old_e, now, new_e, 20, result));
        t.truth(find(result, "\"unit\":\"page_symbol_pairs\",\"total\":1,\"emitted\":1") >= 0);
        t.truth(find(result, str("\"symbol\":\"", symbol, "\"")) >= 0);
    }
}

fn test_distinct_unwitnessed_revision_facts(t: Test&) {
    let identity = "Page:Alpha\tgame identity\tItem:A\n";
    let revision41 = "Page:Alpha\trevision\t=41\n";
    let revision42 = "Page:Alpha\trevision\t=42\n";
    let witness41 = "Page:Alpha\trevision\t=41\tAlpha\t41\t0\tdirect\n";
    let witness42 = "Page:Alpha\trevision\t=42\tAlpha\t42\t0\tdirect\n";
    let citation41 = "Page:Alpha\tgame identity\tItem:A\tAlpha\t41\t1\tdirect\n";
    let citation42 = "Page:Alpha\tgame identity\tItem:A\tAlpha\t42\t1\tdirect\n";
    let facts = str(identity, revision41, revision41, revision42);
    // Duplicate facts and repeated witnesses satisfy only the same metadata
    // declaration; an alternative without evidence remains separately held.
    var partial = maintainer::PlanWiki {};
    let evidence = str(witness41, witness41, citation41);
    t.truth(maintainer::plan_load_wiki(partial, facts, evidence));
    var result = str("");
    maintainer::plan_write_page(result, partial, "Page:Alpha");
    t.truth(find(result, "\"page_revision\":null,\"page_revision_conflict\":true,\"page_revision_unverified\":true") >= 0);
    let complete_evidence = str(evidence, witness42);
    var complete = maintainer::PlanWiki {};
    t.truth(maintainer::plan_load_wiki(complete, facts, complete_evidence));
    result.clear();
    maintainer::plan_write_page(result, complete, "Page:Alpha");
    t.truth(find(result, "\"page_revision\":null,\"page_revision_conflict\":true") >= 0);
    t.is_false(find(result, "\"page_revision_unverified\":true") >= 0);
    // The first observed revision remains the reported raw observation,
    // not the last citation or a guess from absent metadata.
    for a_first in [true, false] {
        let citations = if a_first { str(citation41, citation42) } else { str(citation42, citation41) };
        var observed = maintainer::PlanWiki {};
        t.truth(maintainer::plan_load_wiki(observed, identity, citations));
        result.clear();
        maintainer::plan_write_page(result, observed, "Page:Alpha");
        t.truth(find(result, str("\"observed_revision\":", if a_first { 41 } else { 42 }, ",\"page_revision_unconfirmed\":true")) >= 0);
    }
}
