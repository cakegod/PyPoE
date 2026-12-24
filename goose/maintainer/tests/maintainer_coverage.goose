import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import json;
import testing from "../../../tools/vendor/goose-test/testing";

let one_page = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"lastrevid\":10,\"revisions\":[{\"revid\":10,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"[[Other]]\\n\"}}}]}]}}";
let game_facts = "Item:Metadata/Items/Fixture\tis_in_game\t=true\n";
let wiki_facts = "Page:Alpha\trevision\t=10\nPage:Alpha\tlinks\tPage:Other\n";
let wiki_evidence = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\nPage:Alpha\tlinks\tPage:Other\tAlpha\t10\t1\tdirect\n";

fn test_verified_coverage(t: Test&) {
    var c = maintainer::Corpus {};
    t.equal(c.corpus_add(maintainer::corpus_site, one_page), maintainer::CorpusResult.Added);
    var v = maintainer::CoverageVerification {};
    t.truth(maintainer::init_coverage_verification(v, c, wiki_facts, wiki_evidence));
    t.truth(maintainer::verify_coverage_batch(v, c, one_page, maintainer::CorpusFormat.Api));
    t.equal(v.pages[0].status, maintainer::ReplayStatus.Reproduced);
    var out = str("");
    t.truth(maintainer::audit_verified_coverage(c, v, game_facts, wiki_facts, wiki_evidence, 10, out));
    t.truth(find(out, "\"reproduced_pages\":1") >= 0);
    t.truth(find(out, "\"gap_review_ids\":1") >= 0);
    let fake = str(wiki_facts, "Page:Alpha\tgame identity\tItem:Metadata/Items/Fixture\n");
    let fake_ev = str(wiki_evidence, "Page:Alpha\tgame identity\tItem:Metadata/Items/Fixture\tAlpha\t10\t1\tdirect\n");
    var bad = maintainer::CoverageVerification {};
    t.truth(maintainer::init_coverage_verification(bad, c, fake, fake_ev));
    t.truth(maintainer::verify_coverage_batch(bad, c, one_page, maintainer::CorpusFormat.Api));
    t.equal(bad.pages[0].status, maintainer::ReplayStatus.Mismatch);
    out.clear();
    t.truth(maintainer::audit_verified_coverage(c, bad, game_facts, fake, fake_ev, 10, out));
    t.truth(find(out, "\"supplied_exact_identity_ids\":1,\"exact_identity_ids\":0,\"source_reproduced_identity_ids\":0") >= 0);
    out.clear();
    t.is_false(maintainer::audit_verified_coverage(c, v, game_facts, fake, fake_ev, 10, out));
    t.equal(out.len, 0);
}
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
fn test_active_coverage(t: Test&) { t.truth(active_coverage_checks()); }

fn test_replay_unassigned_and_partial_scope(t: Test&) {
    var c = maintainer::Corpus {};
    t.equal(c.corpus_add(maintainer::corpus_site, one_page), maintainer::CorpusResult.Added);
    let orphan = str(wiki_facts, "CargoField:bogus.field\tin_table\tCargoTable:bogus\n");
    var bad = maintainer::CoverageVerification {};
    t.is_false(maintainer::init_coverage_verification(bad, c, orphan, wiki_evidence));
    t.is_false(bad.ready); t.equal(bad.pages.len, 0);
    // Legitimate external evidence is outside the replay scope, not an
    // invalid inferred source absence or verified selected-partition proof.
    let outside = str(wiki_facts, "Page:Outside\trevision\t=12\nPage:Outside\tlinks\tPage:Other\n");
    let outside_ev = str(wiki_evidence, "Page:Outside\trevision\t=12\tOutside\t12\t0\tdirect\nPage:Outside\tlinks\tPage:Other\tOutside\t12\t1\tdirect\n");
    var v = maintainer::CoverageVerification {};
    t.truth(maintainer::init_coverage_verification(v, c, outside, outside_ev));
    t.truth(maintainer::verify_coverage_batch(v, c, one_page, maintainer::CorpusFormat.Api));
    var out = str("");
    t.truth(maintainer::audit_verified_coverage(c, v, game_facts, outside, outside_ev, 10, out));
    t.truth(find(out, "\"reproduced_pages\":1") >= 0);
    t.truth(find(out, "\"outside_source_evidence_rows\":2,\"supplied_partition_complete\":false") >= 0);
    // An omitted legitimate lexical edge invalidates replay, but does not
    // suppress a valid positive runtime parse observation.
    let short = "Page:Alpha\trevision\t=10\n";
    let short_ev = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\n";
    var missing = maintainer::CoverageVerification {};
    t.truth(maintainer::init_coverage_verification(missing, c, short, short_ev));
    t.truth(maintainer::verify_coverage_batch(missing, c, one_page, maintainer::CorpusFormat.Api));
    t.equal(missing.pages[0].status, maintainer::ReplayStatus.Mismatch);
    let parse = "{\"parse\":{\"title\":\"Alpha\",\"pageid\":1,\"revid\":10,\"links\":[{\"ns\":0,\"title\":\"Other\",\"exists\":true}]}}";
    let sha = source::sha256_hex(parse);
    let cap = maintainer::ParseCapture { "Alpha", 0, 1, 10, "2026-01-01T00:00:00Z", sha, "https://www.poe2wiki.net" };
    out.clear();
    let present: maintainer::ParseCapture? = cap;
    t.truth(maintainer::audit_verified_coverage(c, missing, game_facts, short, short_ev, 10, out, present, parse));
    t.truth(find(out, "\"mismatched_pages\":1") >= 0);
    t.truth(find(out, "\"static_comparison_binding\":\"unavailable\"") >= 0);
    t.truth(find(out, "Page:Other") >= 0);
}
