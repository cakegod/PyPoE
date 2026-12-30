import observed from "..";
import source from "../../source";
import profiling from "../../profiling";
import game from "../../game";
import storage from "../../storage";
import formats from "../../formats";
import testing;
import std;

let base_start = "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6214,\"revid\":150406";
let base_end = "}}";
let page_facts = "Page:Fireball\trevision\t=150406\nPage:Fireball\ttranscludes\tPage:Template:Item\nPage:Fireball\ttranscludes\tPage:Template:Unlisted\nPage:Fireball\tlinks\tPage:Skill gem\nPage:Fireball\tlinks\tPage:Category:Fire skills\nPage:Fireball\tlinks\tPage:Unlisted link\nPage:Fireball\tloads_module\tResourceLoader:ext.example\n";
let page_evidence = "Page:Fireball\trevision\t=150406\tFireball\t150406\t0\tdirect\nPage:Fireball\ttranscludes\tPage:Template:Item\tFireball\t150406\t3\tdirect\nPage:Fireball\ttranscludes\tPage:Template:Unlisted\tFireball\t150406\t4\tdirect\nPage:Fireball\tlinks\tPage:Skill gem\tFireball\t150406\t5\tdirect\nPage:Fireball\tlinks\tPage:Category:Fire skills\tFireball\t150406\t6\tcandidate\nPage:Fireball\tlinks\tPage:Unlisted link\tFireball\t150406\t7\tcandidate\nPage:Fireball\tloads_module\tResourceLoader:ext.example\tFireball\t150406\t8\tcandidate\n";

fn capture_for(digest: u8[:]) -> maintainer::ParseCapture {
    return maintainer::ParseCapture { "Fireball", 0, 6214, 150406, "2026-12-24T06:49:00Z", digest, "https://www.poe2wiki.net" };
}
fn compare_fixture(raw: u8[:], facts: u8[:], evidence: u8[:], observed_rows: u8[>..]&, coverage: u8[>..]&, comparison: u8[>..]&) -> bool {
    let digest = source::sha256_hex(raw);
    let capture = capture_for(digest);
    return maintainer::compare_observed(raw, capture, facts, evidence, observed_rows, coverage, comparison, source::sha256_hex);
}
fn reject<T>(t: T&, raw: u8[:], facts: u8[:] = "", evidence: u8[:] = "") {
    var obs = str("untouched"); var cov = str("untouched"); var cmp = str("untouched");
    t.check(!(compare_fixture(raw, facts, evidence, obs, cov, cmp)), raw);
    t.equal(obs[..], "untouched"); t.equal(cov[..], "untouched"); t.equal(cmp[..], "untouched");
}
