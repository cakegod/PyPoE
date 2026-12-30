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
import .maintainer_coverage_helpers;

fn verified_coverage(t: Test&) {
    var c = maintainer::Corpus {};
    t.equal(c.corpus_add(maintainer::corpus_site, one_page), maintainer::CorpusResult.Added);
    var v = maintainer::CoverageVerification {};
    t.check(maintainer::init_coverage_verification(v, c, wiki_facts, wiki_evidence));
    t.check(maintainer::verify_coverage_batch(v, c, one_page, maintainer::CorpusFormat.Api));
    t.equal(v.pages[0].status, maintainer::ReplayStatus.Reproduced);
    var out = str("");
    t.check(maintainer::audit_verified_coverage(c, v, game_facts, wiki_facts, wiki_evidence, 10, out));
    t.check(find(out, "\"reproduced_pages\":1") >= 0);
    t.check(find(out, "\"gap_review_ids\":1") >= 0);
    let fake = str(wiki_facts, "Page:Alpha\tgame identity\tItem:Metadata/Items/Fixture\n");
    let fake_ev = str(wiki_evidence, "Page:Alpha\tgame identity\tItem:Metadata/Items/Fixture\tAlpha\t10\t1\tdirect\n");
    var bad = maintainer::CoverageVerification {};
    t.check(maintainer::init_coverage_verification(bad, c, fake, fake_ev));
    t.check(maintainer::verify_coverage_batch(bad, c, one_page, maintainer::CorpusFormat.Api));
    t.equal(bad.pages[0].status, maintainer::ReplayStatus.Mismatch);
    out.clear();
    t.check(maintainer::audit_verified_coverage(c, bad, game_facts, fake, fake_ev, 10, out));
    t.check(find(out, "\"supplied_exact_identity_ids\":1,\"exact_identity_ids\":0,\"source_reproduced_identity_ids\":0") >= 0);
    out.clear();
    t.check(!(maintainer::audit_verified_coverage(c, v, game_facts, fake, fake_ev, 10, out)));
    t.equal(out.len, 0);
}
fn active_coverage(t: Test&) { t.check(active_coverage_checks()); }

fn replay_unassigned_and_partial_scope(t: Test&) {
    var c = maintainer::Corpus {};
    t.equal(c.corpus_add(maintainer::corpus_site, one_page), maintainer::CorpusResult.Added);
    let orphan = str(wiki_facts, "CargoField:bogus.field\tin_table\tCargoTable:bogus\n");
    var bad = maintainer::CoverageVerification {};
    t.check(!(maintainer::init_coverage_verification(bad, c, orphan, wiki_evidence)));
    t.check(!(bad.ready)); t.equal(bad.pages.len, 0);
    // Legitimate external evidence is outside the replay scope, not an
    // invalid inferred source absence or verified selected-partition proof.
    let outside = str(wiki_facts, "Page:Outside\trevision\t=12\nPage:Outside\tlinks\tPage:Other\n");
    let outside_ev = str(wiki_evidence, "Page:Outside\trevision\t=12\tOutside\t12\t0\tdirect\nPage:Outside\tlinks\tPage:Other\tOutside\t12\t1\tdirect\n");
    var v = maintainer::CoverageVerification {};
    t.check(maintainer::init_coverage_verification(v, c, outside, outside_ev));
    t.check(maintainer::verify_coverage_batch(v, c, one_page, maintainer::CorpusFormat.Api));
    var out = str("");
    t.check(maintainer::audit_verified_coverage(c, v, game_facts, outside, outside_ev, 10, out));
    t.check(find(out, "\"reproduced_pages\":1") >= 0);
    t.check(find(out, "\"outside_source_evidence_rows\":2,\"supplied_partition_complete\":false") >= 0);
    // An omitted legitimate lexical edge invalidates replay, but does not
    // suppress a valid positive runtime parse observation.
    let short = "Page:Alpha\trevision\t=10\n";
    let short_ev = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\n";
    var missing = maintainer::CoverageVerification {};
    t.check(maintainer::init_coverage_verification(missing, c, short, short_ev));
    t.check(maintainer::verify_coverage_batch(missing, c, one_page, maintainer::CorpusFormat.Api));
    t.equal(missing.pages[0].status, maintainer::ReplayStatus.Mismatch);
    let parse = "{\"parse\":{\"title\":\"Alpha\",\"pageid\":1,\"revid\":10,\"links\":[{\"ns\":0,\"title\":\"Other\",\"exists\":true}]}}";
    let sha = source::sha256_hex(parse);
    let cap = maintainer::ParseCapture { "Alpha", 0, 1, 10, "2026-01-01T00:00:00Z", sha, "https://www.poe2wiki.net" };
    out.clear();
    let present: maintainer::ParseCapture? = cap;
    t.check(maintainer::audit_verified_coverage(c, missing, game_facts, short, short_ev, 10, out, present, parse));
    t.check(find(out, "\"mismatched_pages\":1") >= 0);
    t.check(find(out, "\"static_comparison_binding\":\"unavailable\"") >= 0);
    t.check(find(out, "Page:Other") >= 0);
}
