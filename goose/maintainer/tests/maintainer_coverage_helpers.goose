import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import json;
import testing;

let one_page = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"lastrevid\":10,\"revisions\":[{\"revid\":10,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"[[Other]]\\n\"}}}]}]}}";
let game_facts = "Item:Metadata/Items/Fixture\tis_in_game\t=true\n";
let wiki_facts = "Page:Alpha\trevision\t=10\nPage:Alpha\tlinks\tPage:Other\n";
let wiki_evidence = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\nPage:Alpha\tlinks\tPage:Other\tAlpha\t10\t1\tdirect\n";
fn active_coverage_checks() -> bool {
    fn check(ok: bool) { if !ok { return false from active_coverage_checks; } }
    var c = maintainer::Corpus {}; var g = maintainer::ActiveGeneration { c };
    let pin = source::sha256_hex(one_page);
    let added = maintainer::generation_add_source(g, one_page, maintainer::CorpusFormat.Api, pin);
    if !added { return false; }
    check(maintainer::generation_seal(g));
    var manifest = str(""); check(maintainer::generation_manifest(g, manifest));
    var fresh_c = maintainer::Corpus {}; var fresh = maintainer::ActiveGeneration { fresh_c };
    check(maintainer::generation_load_manifest(fresh, manifest));
    var v = maintainer::CoverageVerification {};
    check(maintainer::init_active_coverage_verification(v, fresh, wiki_facts, wiki_evidence));
    check(!maintainer::verify_active_coverage_source(v, fresh, 0, str(one_page, " ")));
    check(v.pages[0].status == maintainer::ReplayStatus.Pending);
    check(maintainer::verify_active_coverage_source(v, fresh, 0, one_page));
    check(maintainer::generation_seal(fresh));
    var out = str("");
    check(maintainer::audit_verified_active_coverage(fresh, v, game_facts, wiki_facts, wiki_evidence, 10, out));
    check(find(out, "\"reproduced_pages\":1") >= 0);
    check(find(out, "\"active_pages\":1") >= 0);
    check(find(out, "\"complete_namespaces\":[]") >= 0);
    check(find(out, "\"inactive_retained_source_rows\":0") >= 0);
    return true;
}
