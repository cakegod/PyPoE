import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

const game_data = "Skill:FireballPlayer\tname\t=Fireball\nSkill:FireballPlayer\tprimary\tStatSet:Fireball\nStatSet:Fireball\tstat\tStat:damage_fire\nStatSet:Fireball\tvalue\t=30\n";
const wiki_data = "Page:Fireball\tgame identity\tSkill:FireballPlayer\nPage:Fireball\ttranscludes\tTemplate:Item\nPage:Fireball\tgame identity unresolved\t=Historical\nTemplate:Item\ttranscluded from\tPage:Fireball\nPage:Fireball\trevision\t=42\nPage:Template:Item\trevision\t=13\n";
const proof = "Page:Fireball\tgame identity\tSkill:FireballPlayer\tFireball\t42\t5\tdirect\nPage:Fireball\ttranscludes\tTemplate:Item\tFireball\t42\t1\tdirect\nPage:Fireball\tgame identity unresolved\t=Historical\tFireball\t42\t2\tunresolved\nTemplate:Item\ttranscluded from\tPage:Fireball\tTemplate:Item\t13\t4\tcandidate\nPage:Fireball\trevision\t=42\tFireball\t42\t0\tdirect\nPage:Template:Item\trevision\t=13\tTemplate:Item\t13\t0\tdirect\n";

fn test_exact_retrieval_graph_and_provenance(t: Test&) {
    var out = str("");
    t.truth(maintainer::retrieve(game_data, wiki_data, proof, "Skill:FireballPlayer", 20, out));
    t.truth(find(out, "Skill:FireballPlayer\texact_id\t1\tSkill:FireballPlayer\tname\t=Fireball\tgame\t\t\t\tgame_fact\t") >= 0);
    t.truth(find(out, "Skill:FireballPlayer\texact_id\t1\tPage:Fireball\tgame identity\tSkill:FireballPlayer\twiki\tFireball\t42\t5\tdirect\tdirect\tverified\t") >= 0);
    t.truth(find(out, "StatSet:Fireball\tstat\tStat:damage_fire\tgame\t\t\t\tgame_fact\t") >= 0);
    t.truth(find(out, "Template:Item\ttranscluded from\tPage:Fireball\twiki\tTemplate:Item\t13\t4\tcandidate\tcandidate\tverified\t") >= 0);
    t.truth(find(out, "Page:Fireball\tgame identity unresolved\t=Historical\twiki\tFireball\t42\t2\tunresolved\t") >= 0);
    let lines = split(out, '\n');
    for line, i in lines {
        if i == 0 || line.len == 0 { continue; }
        let fields = split(line, '\t'); t.equal(fields.len, 16);
        let rank, valid = parse_int(fields[0]); t.truth(valid); t.equal(rank, i);
        let distance, ok = parse_int(fields[1]); t.truth(ok && distance >= 0 && distance <= 6);
    }
    var again = str("");
    t.truth(maintainer::retrieve(game_data, wiki_data, proof, "Skill:FireballPlayer", 20, again));
    t.equal(out[..], again[..]);
}
fn test_lexical_and_ambiguity(t: Test&) {
    let game = str(game_data, "Gem:AltFireball\tname\t=Fireball\n");
    var out = str("");
    t.truth(maintainer::retrieve(game, wiki_data, proof, "How do I find Fireball?", 10, out));
    // Page, Skill, Gem and StatSet all have that exact display label.
    t.truth(find(out, "\tGem:AltFireball\texact_label\t4\t") >= 0);
    t.truth(find(out, "\tPage:Fireball\texact_label\t4\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, wiki_data, proof, "Skill:Missing", 10, out));
    t.equal(out[..], maintainer::retrieval_header);
    out.clear();
    t.truth(maintainer::retrieve(game, wiki_data, proof, "fireball player", 10, out));
    t.truth(find(out, "Skill:FireballPlayer\tlexical\t1\t") >= 0);
}
fn test_budget_cycles_and_large_hub(t: Test&) {
    var game = str("Skill:Hub\tname\t=Hub\nSkill:Hub\tself\tSkill:Hub\n");
    for i in 4096 { format(game, "Skill:Other", i, "\tuses\tSkill:Hub\nSkill:Hub\tuses\tSkill:Other", i, "\n"); }
    var out = str("");
    t.truth(maintainer::retrieve(game, "", "", "Skill:Hub", 4, out));
    t.equal(split(out, '\n').len, 6);
    t.truth(find(out, "\ttruncated\n") >= 0);
    t.truth(find(out, "Skill:Hub\tuses\tSkill:Other4095") >= 0);
    t.truth(find(out, "Skill:Other4095\tuses\tSkill:Hub") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, "", "", "Skill:Hub", 1000, out));
    // Hub is bounded to 16 edges in each direction and 8 literal rows; even
    // though edges point back and forth no fact is repeated. The self-edge
    // is in a separate supporting lane and is retained once.
    t.equal(split(out, '\n').len, 36);
    t.truth(find(out, "\ttruncated\n") >= 0);
}
fn test_citations_and_strict_validation(t: Test&) {
    let row = "Skill:S\tprimary\tStatSet:S";
    let game = str(row, "\n"); let wiki = str(row, "\nPage:Unverified\tclaims\tSkill:S\n");
    let e = str(row, "\tS\t2\t1\tcandidate\n", row, "\tS\t4\t1\tdirect\n", row, "\tS\t4\t1\tdirect\n", row, "\tS\t6\t3\tdirect\n", row, "\tS\t7\t4\tdirect\n");
    var out = str("");
    t.truth(maintainer::retrieve(game, wiki, e, "Skill:S", 20, out));
    t.truth(find(out, "\tgame\t\t\t\tgame_fact\t") >= 0);
    t.truth(find(out, "\twiki\tS\t4\t1\tdirect\tunresolved\tconflict\t") >= 0);
    t.truth(find(out, "\twiki\tS\t6\t3\tdirect\t") >= 0);
    t.truth(find(out, "\twiki\tS\t7\t4\tdirect\t") < 0);
    t.truth(find(out, "\twiki\tS\t2\t1\tcandidate\t") >= 0);
    t.truth(find(out, "Page:Unverified\tclaims\tSkill:S\twiki\t\t\t\tunresolved\t") >= 0);
    out.clear(); out.append("unchanged");
    for bad in ["missing", "Skill:A\tuses\t", "Skill:A\tuses\tSkill:", "Skill:A\t\tSkill:B", "Skill:A\tuses\tSkill:B\textra", "Skill:A\tuses\tSkill:B\r", "Skill:A\tname\t=\x00bad"] {
        t.is_false(maintainer::retrieve(bad, wiki, e, "Skill:S", 10, out));
        t.equal(out[..], "unchanged");
    }
    t.is_false(maintainer::retrieve(game, "", e, "Skill:S", 10, out));
    t.is_false(maintainer::retrieve(game, wiki, str(row, "\tS\t0\t1\tdirect"), "Skill:S", 10, out));
    t.is_false(maintainer::retrieve(game, wiki, str(row, "\tS\t1\t0\tdirect"), "Skill:S", 10, out));
    t.is_false(maintainer::retrieve(game, wiki, str(row, "\tS\t1\t1\tguessed"), "Skill:S", 10, out));
    t.is_false(maintainer::retrieve(game, wiki, e, "Skill:S", 0, out));
    t.is_false(maintainer::retrieve(game, wiki, e, "Skill:S", 1001, out));
    t.is_false(maintainer::retrieve(game, wiki, e, "the a and", 10, out));
    t.is_false(maintainer::retrieve(game, wiki, e, "Skill:S\n", 10, out));
    t.equal(out[..], "unchanged");
}

fn test_page_revision_zero_line(t: Test&) {
    let fact = "Page:Arc\trevision\t=17";
    let wiki = str(fact, "\n");
    var out = str("");
    t.truth(maintainer::retrieve("", wiki, str(fact, "\tArc\t17\t0\tdirect"), "Page:Arc", 1, out));
    t.truth(find(out, "Page:Arc\trevision\t=17\twiki\tArc\t17\t0\tdirect\tdirect\tverified\twithin_bounds\n") >= 0);
    t.is_false(maintainer::retrieve("", wiki, str(fact, "\tArc\t18\t0\tdirect"), "Page:Arc", 1, out));
    t.is_false(maintainer::retrieve("", wiki, str(fact, "\tOther\t17\t0\tdirect"), "Page:Arc", 1, out));
    t.is_false(maintainer::retrieve("", wiki, str(fact, "\tArc\t17\t0\tcandidate"), "Page:Arc", 1, out));
}

fn test_revision_provenance_conflict(t: Test&) {
    let game = "Skill:A\tname\t=A skill\n";
    let identity = "Page:P\tgame identity\tSkill:A";
    let proof = str(identity, "\tP\t42\t2\tdirect\n");
    let metadata = "Page:P\trevision\t=42";
    let verified = str(metadata, "\tP\t42\t0\tdirect\n");
    var out = str("");
    t.truth(maintainer::retrieve(game, identity, proof, "Skill:A", 20, out));
    t.truth(find(out, "\tP\t42\t2\tdirect\tcandidate\tmissing\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, str(identity, "\n", metadata), proof, "Skill:A", 20, out));
    t.truth(find(out, "\tP\t42\t2\tdirect\tunresolved\tunverified\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, str(identity, "\n", metadata), str(proof, verified), "Skill:A", 20, out));
    t.truth(find(out, "\tP\t42\t2\tdirect\tdirect\tverified\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, str(identity, "\nPage:P\trevision\t=41"), proof, "Skill:A", 20, out));
    t.truth(find(out, "\tP\t42\t2\tdirect\tunresolved\tconflict\t") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, str(identity, "\n", metadata, "\nPage:P\trevision\t=41"), str(proof, verified), "Skill:A", 20, out));
    t.truth(find(out, "\tP\t42\t2\tdirect\tunresolved\tconflict\t") >= 0);
    out.clear();
    // The conflict is discovered in a third witness that is beyond the
    // display cap. It still invalidates the first witness's certification.
    let conflicting = str(proof, identity, "\tP\t42\t3\tdirect\n", identity, "\tP\t43\t4\tdirect\n", verified);
    t.truth(maintainer::retrieve(game, str(identity, "\n", metadata), conflicting, "Page:P", 1, out));
    t.equal(split(out, '\n').len, 3);
    t.truth(find(out, "\tdirect\tunresolved\tconflict\ttruncated\n") >= 0);
    out.clear();
    t.truth(maintainer::retrieve(game, str(identity, "\n", metadata), conflicting, "Skill:A", 20, out));
    t.truth(find(out, "\tP\t42\t2\tdirect\tunresolved\tconflict\ttruncated\n") >= 0);
    t.is_false(maintainer::retrieve(game, str(identity, "\n", metadata), str(proof, metadata, "\tP\t42\t3\tdirect\n"), "Skill:A", 20, out));
    // Same exact relationship claimed by a different page is a candidate,
    // even if that other revision is independently verified.
    let other = "Page:Other\trevision\t=17";
    out.clear();
    t.truth(maintainer::retrieve(game, str(identity, "\n", other), str(identity, "\tOther\t17\t2\tdirect\n", other, "\tOther\t17\t0\tdirect\n"), "Skill:A", 20, out));
    t.truth(find(out, "\tOther\t17\t2\tdirect\tcandidate\tverified\t") >= 0);
}

fn test_origin_domain_guard(t: Test&) {
    let game = "Skill:A\tname\t=A skill\n";
    var out = str("");
    for kind in ["Page", "CargoTable", "CargoField", "CSSClass", "CSSId", "ResourceLoader", "TemplateParam", "LuaFunction", "Article"] {
        t.is_false(maintainer::retrieve(str(kind, ":A\tclaims\tSkill:A"), "", "", "Skill:A", 5, out));
        t.is_false(maintainer::retrieve(str("Skill:A\tclaims\t", kind, ":A"), "", "", "Skill:A", 5, out));
    }
    t.truth(maintainer::retrieve(str(game, "Skill:A\tnote\t=Page:B"), "", "", "Skill:A", 5, out));
    t.truth(find(out, "game_fact\tgame_fact\tnot_applicable\t") >= 0);
}

fn test_adaptive_schema_route_survives_generic_hub(t: Test&) {
    let path = "Page:Arc\ttranscludes\tPage:Template:Item\nPage:Template:Item\tinvokes\tPage:Module:Item\nPage:Module:Item\trequires\tPage:Module:Item/data\nPage:Module:Item/data\treads_field\tCargoField:items.stat_text\n";
    var wiki = str(path);
    for i in 4096 { format(wiki, "Page:Arc\tlinks\tPage:Distraction", i, "\n"); }
    var out = str("");
    t.truth(maintainer::retrieve("", wiki, "", "Page:Arc | cargo", 4, out));
    let lines = split(out, '\n'); t.equal(lines.len, 6);
    let route = split(path, '\n');
    for i in 4 {
        let fields = split(lines[i + 1], '\t'); let expected = split(route[i], '\t');
        t.equal(fields[1], str(i + 1));
        for j in 3 { t.equal(fields[5 + j], expected[j]); }
        t.equal(fields[15], "truncated"); // undelivered navigation links
    }
    out.clear();
    t.truth(maintainer::retrieve("", wiki, "", "Which cargo field does Arc use?", 4, out));
    t.truth(find(out, "Page:Module:Item/data\treads_field\tCargoField:items.stat_text") >= 0);
    t.truth(find(out, "Page:Distraction") < 0);
}
fn test_adaptive_acquisition_and_provenance_budget(t: Test&) {
    var game = str("Gem:Arc\tprimary\tSkill:Arc\nItem:Arc\tvariant\tGem:Arc\nSkill:Arc\tname\t=Arc\n");
    for i in 4096 { format(game, "Skill:Arc\tActiveSkillTypes ", i, "\tMechanic:Type", i, "\n"); }
    let wiki = "Page:Arc\tgame identity\tItem:Arc\nPage:Arc\trevision\t=42\n";
    let evidence = "Page:Arc\tgame identity\tItem:Arc\tArc\t42\t5\tdirect\nPage:Arc\tgame identity\tItem:Arc\tArc\t42\t6\tdirect\nPage:Arc\tgame identity\tItem:Arc\tArc\t43\t7\tdirect\nPage:Arc\trevision\t=42\tArc\t42\t0\tdirect\n";
    var out = str("");
    t.truth(maintainer::retrieve(game, wiki, evidence, "Skill:Arc | acquisition", 3, out));
    let rows = split(out, '\n'); t.equal(rows.len, 5);
    t.truth(find(rows[1], "\tGem:Arc\tprimary\tSkill:Arc\t") >= 0);
    t.truth(find(rows[2], "\tItem:Arc\tvariant\tGem:Arc\t") >= 0);
    t.truth(find(rows[3], "\tPage:Arc\tgame identity\tItem:Arc\twiki\tArc\t42\t5\tdirect\tunresolved\tconflict\ttruncated") >= 0);
    t.truth(find(out, "Mechanic:Type") < 0);
    var again = str(""); t.truth(maintainer::retrieve(game, wiki, evidence, "Skill:Arc | acquisition", 3, again));
    t.equal(out[..], again[..]);
}
fn test_adaptive_depth_and_connected_cycle(t: Test&) {
    var wiki = str("");
    for i in 9 { format(wiki, "Page:P", i, "\ttranscludes\tPage:P", i + 1, "\n"); }
    wiki.append("Page:P1\trequires\tPage:P0\n");
    var out = str("");
    t.truth(maintainer::retrieve("", wiki, "", "Page:P0 | code", 100, out));
    t.truth(find(out, "Page:P5\ttranscludes\tPage:P6") >= 0);
    t.truth(find(out, "Page:P6\ttranscludes\tPage:P7") < 0);
    var reached: const u8[:][>..] = []; reached.push("Page:P0");
    for row, i in split(out, '\n') {
        if i == 0 || row.len == 0 { continue; }
        let fields = split(row, '\t'); let from = fields[5]; let target = fields[7];
        t.truth(contains(reached, from) || contains(reached, target));
        if !contains(reached, from) { reached.push(from); }
        if !contains(reached, target) { reached.push(target); }
        let depth, ok = parse_int(fields[1]); t.truth(ok && depth <= 6);
        t.equal(fields[15], "truncated");
    }
}

fn test_adaptive_typed_editor_dependencies(t: Test&) {
    let wiki = "Page:Arc\tpasses parameter\tTemplateParam:Template:Item#skill\nTemplateParam:Template:Item#skill\tdeclared_by\tPage:Template:Item\nPage:Template:Item\tcalls function\tLuaFunction:Module:Item#render\nLuaFunction:Module:Item#render\tdeclared_by\tPage:Module:Item\nPage:Module:Item\tuses_class\tCSSClass:item-box\nCSSClass:item-box\tstyled_by\tPage:MediaWiki:Common.css\n";
    var out = str("");
    t.truth(maintainer::retrieve("", wiki, "", "TemplateParam:Template:Item#skill | code", 6, out));
    t.truth(find(out, "Page:Template:Item\tcalls function\tLuaFunction:Module:Item#render") >= 0);
    t.truth(find(out, "LuaFunction:Module:Item#render\tdeclared_by\tPage:Module:Item") >= 0);
    out.clear();
    t.truth(maintainer::retrieve("", wiki, "", "CSSClass:item-box | style", 2, out));
    t.truth(find(out, "CSSClass:item-box\tstyled_by\tPage:MediaWiki:Common.css") >= 0);
    t.truth(find(out, "Page:Module:Item\tuses_class\tCSSClass:item-box") >= 0);
    t.is_false(maintainer::retrieve("", wiki, "", "CSSClass:item-box | unsupported", 2, out));
}

fn test_batch_isolation_and_exact_results(t: Test&) {
    let game = str(game_data, "Gem:AltFireball\tname\t=Fireball\n");
    let wiki = str(wiki_data, "Page:Fireball\tpasses parameter\tTemplateParam:Template:Item#skill\nTemplateParam:Template:Item#skill\tdeclared_by\tPage:Template:Item\nPage:Template:Item\tcalls function\tLuaFunction:Module:Item#render\n");
    let evidence = str(proof, "Page:Fireball\tpasses parameter\tTemplateParam:Template:Item#skill\tFireball\t43\t6\tdirect\n");
    let requests = [maintainer::RetrievalQuery { "Skill:FireballPlayer | acquisition", 7 },
        maintainer::RetrievalQuery { "Page:Fireball | code", 20 },
        maintainer::RetrievalQuery { "How do I find Fireball?", 4 },
        maintainer::RetrievalQuery { "Page:Fireball | bogus", 1 },
        maintainer::RetrievalQuery { "Skill:FireballPlayer", 0 },
        maintainer::RetrievalQuery { "Page:Fireball\n", 1 },
        maintainer::RetrievalQuery { "the a and", 10 },
        maintainer::RetrievalQuery { "Skill:Missing", 10 },
        maintainer::RetrievalQuery { "TemplateParam:Template:Item#skill | usage", 1 },
        maintainer::RetrievalQuery { "LuaFunction:Module:Item#render | code", 50 },
        maintainer::RetrievalQuery { "Skill:FireballPlayer | acquisition", 7 }];
    var calls = 0; var first = str("");
    t.truth(maintainer::retrieve_many(game, wiki, evidence, requests) { i, ok, result =>
        t.equal(i, calls); calls++;
        var expected = str("");
        let single = maintainer::retrieve(game, wiki, evidence, requests[i].query, requests[i].limit, expected);
        t.equal(ok, single); t.equal(result, expected[..]);
        if i >= 3 && i <= 6 { t.is_false(ok); t.equal(result.len, 0); }
        if i == 7 { t.truth(ok); t.equal(result, maintainer::retrieval_header); }
        if i == 0 { first.append(result); }
        if i == requests.len - 1 { t.equal(result, first[..]); }
        if i == 1 { t.truth(find(result, "\tdirect\tunresolved\tconflict\t") >= 0); }
    });
    t.equal(calls, requests.len);
}

fn test_batch_shared_corpus_and_budget_fail_closed(t: Test&) {
    let requests = [maintainer::RetrievalQuery { "Page:Fireball", 1 }];
    var calls = 0;
    for kind in ["TemplateParam", "LuaFunction"] {
        let forged = str(kind, ":Fake\tclaims\tSkill:FireballPlayer");
        t.is_false(maintainer::retrieve_many(forged, wiki_data, proof, requests) { i, ok, result => calls++; });
    }
    t.is_false(maintainer::retrieve_many(game_data, wiki_data, "orphan", requests) { i, ok, result => calls++; });
    t.is_false(maintainer::retrieve_many(game_data, wiki_data, proof, []) { i, ok, result => calls++; });
    var overcount: maintainer::RetrievalQuery[>..] = []; overcount.push_n(requests[0], 101);
    t.is_false(maintainer::retrieve_many(game_data, wiki_data, proof, overcount) { i, ok, result => calls++; });
    var overrows: maintainer::RetrievalQuery[>..] = []; overrows.push_n(maintainer::RetrievalQuery { "Page:Fireball", 1000 }, 11);
    t.is_false(maintainer::retrieve_many(game_data, wiki_data, proof, overrows) { i, ok, result => calls++; });
    t.equal(calls, 0);
    overrows.pop();
    t.truth(maintainer::retrieve_many(game_data, wiki_data, proof, overrows) { i, ok, result =>
        t.truth(ok); calls++;
    });
    t.equal(calls, 10);
}

fn test_cited_only_borrowed_fact_prefixes(t: Test&) {
    var exact = str(""); var cited = str("");
    t.truth(maintainer::retrieve(game_data, wiki_data, proof, "Skill:FireballPlayer | game", 25, exact));
    t.truth(maintainer::retrieve_cited(game_data, proof, "Skill:FireballPlayer | game", 25, cited));
    t.equal(exact[..], cited[..]);
    let requests = [maintainer::RetrievalQuery { "Skill:FireballPlayer | game", 25 }, maintainer::RetrievalQuery { "", 5 }];
    var called = 0;
    t.truth(maintainer::retrieve_many(game_data, "", proof, requests, true) { i, ok, result =>
        called++; if i == 0 { t.truth(ok); t.equal(result, cited[..]); } else { t.is_false(ok); t.equal(result, ""); }
    });
    t.equal(called, 2);
    var keep = str("keep");
    t.is_false(maintainer::retrieve_cited(game_data, str(proof, "bad\n"), "Skill:FireballPlayer", 10, keep));
    t.is_false(maintainer::retrieve_cited(game_data, proof[..proof.len - 1], "Skill:FireballPlayer", 10, keep));
    t.equal(keep[..], "keep");
}
