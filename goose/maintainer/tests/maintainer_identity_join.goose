import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

const pin = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const commit_pin = "abcdabcdabcdabcdabcdabcdabcdabcdabcdabcd";
fn test_identity_exact_scope(t: Test&) {
    var x = maintainer::IdentityIndex {};
    let left = maintainer::identity_source(x, "items", "captured items", pin);
    let right = maintainer::identity_source(x, "quests", "captured quests", pin);
    t.equal(left, 0); t.equal(right, 1);
    t.truth(maintainer::identity_add(x, left, "Item:Metadata/Items/A", "row:0", "id/line/3", 0));
    t.truth(maintainer::identity_add(x, left, "Item:Metadata/Items/A", "row:0", "id/line/5", 0));
    t.truth(maintainer::identity_add(x, left, "Item:Metadata/Items/A", "row:0", "id/line/3", 0));
    t.truth(maintainer::identity_add(x, right, "Quest:A", "row:0", "id", 0));
    let found = maintainer::identity_lookup(x, "items", "Item:Metadata/Items/A");
    t.equal(found.status, maintainer::IdentityStatus.Unique); t.equal(found.count, 1);
    var locators = str("");
    t.truth(maintainer::identity_evidence(x, found.record) { e => format(locators, e.locator, "\n"); });
    t.equal(locators, "id/line/3\nid/line/5\n");
    t.equal(maintainer::identity_lookup(x, "items", "Item:Metadata/Items/a").status, maintainer::IdentityStatus.Missing);
    t.equal(maintainer::identity_lookup(x, "items", "Quest:A").status, maintainer::IdentityStatus.Missing);
    t.equal(maintainer::identity_lookup(x, "quests", "Item:Metadata/Items/A").status, maintainer::IdentityStatus.Missing);
    t.equal(maintainer::identity_lookup(x, "unknown", "Quest:A").status, maintainer::IdentityStatus.Invalid);
    t.truth(maintainer::identity_add(x, left, "Item:Metadata/Items/A", "row:1", "id/line/10", 1));
    t.equal(maintainer::identity_lookup(x, "items", "Item:Metadata/Items/A").status, maintainer::IdentityStatus.Ambiguous);
    let other = maintainer::identity_source(x, "quests", "second captured quests", pin);
    t.truth(maintainer::identity_add(x, other, "Quest:A", "row:0", "id", 0));
    t.equal(maintainer::identity_lookup(x, "quests", "Quest:A").count, 2);
    t.truth(maintainer::identity_add(x, other, "Quest:B", "row:1", "id/1", 1, true));
    t.equal(maintainer::identity_lookup(x, "quests", "Quest:B").status, maintainer::IdentityStatus.Held);
    t.is_false(maintainer::identity_add(x, other, "Quest:C", "row:1", "id/2", 1));
    t.equal(maintainer::identity_lookup(x, "quests", "Quest:B").status, maintainer::IdentityStatus.Invalid);
}

const article_source = "{\"batchcomplete\":true,\"query\":{\"pages\":[{\"pageid\":12,\"ns\":0,\"title\":\"Same name\",\"lastrevid\":22,\"revisions\":[{\"revid\":22,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Item\\n|class_id=Ring\\n|metadata_id=Metadata/Items/A\\n|name=Same name}}\"}}}]},{\"pageid\":13,\"ns\":10012,\"title\":\"Area:Same name\",\"lastrevid\":23,\"revisions\":[{\"revid\":23,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Area\\n|id=World_A\\n|name=Same name}}\"}}}]}]}}";
fn test_identity_wiki(t: Test&) {
    var x = maintainer::IdentityIndex {}; let sha = source::sha256_hex(article_source);
    t.truth(maintainer::identity_wiki(x, "wiki", "article-source", sha, article_source, maintainer::CorpusFormat.Api));
    let a = maintainer::identity_lookup(x, "wiki", "Item:Metadata/Items/A"); let b = maintainer::identity_lookup(x, "wiki", "Area:World_A");
    t.equal(a.status, maintainer::IdentityStatus.Unique); t.equal(b.status, maintainer::IdentityStatus.Unique);
    if a.record >= 0 && b.record >= 0 {
        t.equal(x.records[a.record].record, "PageId:12"); t.equal(x.records[b.record].record, "PageId:13");
        t.equal(x.records[a.record].ordinal, 0); t.equal(x.records[b.record].ordinal, 1);
        t.truth(maintainer::identity_evidence(x, a.record) { e => t.equal(e.locator, "pageid/12/revision/22/line/3"); });
    }
    t.equal(maintainer::identity_lookup(x, "wiki", "Area:Same name").status, maintainer::IdentityStatus.Missing);
    // Duplicate capture with a different artifact label is still a duplicate
    // observed wiki page in the same scope, not an independent candidate.
    t.is_false(maintainer::identity_wiki(x, "wiki", "second label", sha, article_source, maintainer::CorpusFormat.Api));
    t.equal(maintainer::identity_lookup(x, "wiki", "Area:World_A").status, maintainer::IdentityStatus.Invalid);
    var y = maintainer::IdentityIndex {};
    t.is_false(maintainer::identity_wiki(y, "wiki", "wrong hash", pin, article_source, maintainer::CorpusFormat.Api));
}
fn test_identity_cargo(t: Test&) {
    let q = "{\"action\":\"cargoquery\",\"tables\":\"items=i\",\"fields\":\"i.metadata_id=literal,i.name=id,i._pageID=pid\",\"limit\":10}";
    let r = "{\"cargoquery\":[{\"title\":{\"literal\":\"Metadata/Items/A\",\"id\":\"Same name\",\"pid\":\"12\"}},{\"title\":{\"literal\":\"Metadata/Items/B\",\"id\":\"Same name\",\"pid\":13}}]}";
    let qsha = source::sha256_hex(q); let rsha = source::sha256_hex(r);
    let cap = maintainer::CargoCapture { maintainer::corpus_site, "2026-01-01T00:00:00Z", qsha, rsha };
    var x = maintainer::IdentityIndex {};
    t.truth(maintainer::identity_cargo(x, "cargo", "response", q, r, cap, "i.metadata_id", "Item"));
    let a = maintainer::identity_lookup(x, "cargo", "Item:Metadata/Items/A"); t.equal(a.status, maintainer::IdentityStatus.Unique);
    if a.record >= 0 {
        t.equal(x.records[a.record].record, "CargoRow:0");
        t.truth(maintainer::identity_evidence(x, a.record) { e =>
            t.truth(starts_with(e.locator, "cargoquery/0/title/literal/request/")); t.truth(ends_with(e.locator, "/pageid/12"));
        });
    }
    t.equal(maintainer::identity_lookup(x, "cargo", "Item:Same name").status, maintainer::IdentityStatus.Missing);
    let digest = source::sha256_hex(article_source);
    t.truth(maintainer::identity_wiki(x, "wiki", "article-source", digest, article_source, maintainer::CorpusFormat.Api));
    let wiki_item = maintainer::identity_lookup(x, "wiki", "Item:Metadata/Items/A").record;
    t.equal(maintainer::identity_compare(x, wiki_item, a.record), maintainer::IdentityOwnerStatus.Agreement);
    let mismatch = "{\"cargoquery\":[{\"title\":{\"literal\":\"Metadata/Items/A\",\"id\":\"Same name\",\"pid\":99}}]}";
    let ms = source::sha256_hex(mismatch); let mc = maintainer::CargoCapture { cap.site, cap.captured_at, qsha, ms };
    t.truth(maintainer::identity_cargo(x, "mismatch", "mismatched page", q, mismatch, mc, "i.metadata_id", "Item"));
    t.equal(maintainer::identity_compare(x, wiki_item, maintainer::identity_lookup(x, "mismatch", "Item:Metadata/Items/A").record), maintainer::IdentityOwnerStatus.Conflict);
    // A second independent domain with the same display names; ID fields,
    // aliases and typed owner witnesses remain distinct from item identity.
    let aq = "{\"action\":\"cargoquery\",\"tables\":\"areas=a\",\"fields\":\"a.id=x,a.name=y,a._pageID=pid\",\"limit\":10}";
    let ar = "{\"cargoquery\":[{\"title\":{\"x\":\"World_A\",\"y\":\"Same name\",\"pid\":13}},{\"title\":{\"x\":null,\"y\":\"Same name\",\"pid\":14}},{\"title\":{\"x\":null,\"y\":\"Same name\",\"pid\":15}}]}";
    let aqs = source::sha256_hex(aq); let ars = source::sha256_hex(ar); let ac = maintainer::CargoCapture { cap.site, cap.captured_at, aqs, ars };
    let before = x.records.len;
    t.truth(maintainer::identity_cargo(x, "areas", "areas capture", aq, ar, ac, "a.id", "Area"));
    t.equal(x.records.len, before + 1);
    let area = maintainer::identity_lookup(x, "areas", "Area:World_A");
    t.equal(area.status, maintainer::IdentityStatus.Unique);
    t.equal(maintainer::identity_compare(x, area.record, maintainer::identity_lookup(x, "wiki", "Area:World_A").record), maintainer::IdentityOwnerStatus.Agreement);
    t.equal(maintainer::identity_lookup(x, "areas", "Area:Same name").status, maintainer::IdentityStatus.Missing);
    var y = maintainer::IdentityIndex {};
    // A response label called id does not turn a name into a stable key.
    t.is_false(maintainer::identity_cargo(y, "cargo", "response", q, r, cap, "i.name", "Item"));
    var z = maintainer::IdentityIndex {};
    let bad = "{\"cargoquery\":[{\"title\":{\"literal\":\"Metadata/Items/A\",\"id\":\"Same name\",\"pid\":12}},{\"title\":{\"literal\":\"Metadata/Items/A\",\"id\":\"Same name\",\"pid\":13}}]}";
    let bad_sha = source::sha256_hex(bad); let dup = maintainer::CargoCapture { cap.site, cap.captured_at, qsha, bad_sha };
    t.truth(maintainer::identity_cargo(z, "cargo", "duplicate rows", q, bad, dup, "i.metadata_id", "Item"));
    t.equal(maintainer::identity_lookup(z, "cargo", "Item:Metadata/Items/A").status, maintainer::IdentityStatus.Ambiguous);
    var w = maintainer::IdentityIndex {};
    let partial = "{\"cargoquery\":[{\"title\":{\"literal\":\"Metadata/Items/A\",\"id\":\"Same name\",\"pid\":12}}],\"continue\":{}}";
    let ps = source::sha256_hex(partial); let pc = maintainer::CargoCapture { cap.site, cap.captured_at, qsha, ps };
    t.is_false(maintainer::identity_cargo(w, "cargo", "partial", q, partial, pc, "i.metadata_id", "Item"));
    t.equal(maintainer::identity_lookup(w, "cargo", "Item:Metadata/Items/A").status, maintainer::IdentityStatus.Invalid);
}
const official_raw = "{\"tree\":\"generic\",\"classes\":[{\"ascendancies\":[]}],\"nodes\":{\"root\":{\"in\":[],\"out\":[]},\"1\":{\"skill\":1,\"id\":\"P1\",\"name\":\"Same name\",\"in\":[],\"out\":[]},\"2\":{\"skill\":2,\"id\":\"P2\",\"name\":\"Same name\",\"in\":[],\"out\":[]}},\"skillOverrides\":{\"1\":{\"skill\":1,\"id\":\"P1\",\"name\":\"Other name\"}}}";
fn test_identity_official(t: Test&) {
    var x = maintainer::IdentityIndex {};
    let sha = source::sha256_hex(official_raw); let cap = maintainer::OfficialTreeCapture { commit_pin, sha };
    t.truth(maintainer::identity_official(x, "nodes", "official", cap, official_raw, "Passive"));
    t.truth(maintainer::identity_official(x, "overrides", "official", cap, official_raw, "Passive", "skillOverrides"));
    let a = maintainer::identity_lookup(x, "nodes", "Passive:P1"); let b = maintainer::identity_lookup(x, "overrides", "Passive:P1");
    t.equal(a.status, maintainer::IdentityStatus.Unique); t.equal(b.status, maintainer::IdentityStatus.Unique);
    if a.record >= 0 && b.record >= 0 {
        t.equal(x.records[a.record].record, "TreeNode:1"); t.equal(x.records[b.record].record, "TreeSkillOverride:1");
        t.truth(maintainer::identity_evidence(x, a.record) { e => t.equal(e.locator, "nodes/1/id"); });
    }
    t.equal(maintainer::identity_lookup(x, "nodes", "Passive:Same name").status, maintainer::IdentityStatus.Missing);
    t.truth(maintainer::identity_official(x, "nodes", "additional override", cap, official_raw, "Passive", "skillOverrides"));
    t.equal(maintainer::identity_lookup(x, "nodes", "Passive:P1").status, maintainer::IdentityStatus.Ambiguous);
}
fn test_owner_witness(t: Test&) {
    var x = maintainer::IdentityIndex {};
    let a = maintainer::identity_source(x, "wiki", "wiki.raw", pin); let b = maintainer::identity_source(x, "cargo", "cargo.raw", pin);
    let c = maintainer::identity_source(x, "official", "tree.raw", pin); let d = maintainer::identity_source(x, "draft", "draft.raw", pin);
    let e = maintainer::identity_source(x, "cargo-new", "cargo-new.raw", pin);
    let key = "Passive:P1";
    t.truth(maintainer::identity_add(x, a, key, "PageId:12", "id", 0, false, "PageId:12"));
    t.truth(maintainer::identity_add(x, b, key, "CargoRow:0", "id", 0, false, "PageId:13"));
    t.truth(maintainer::identity_add(x, c, key, "TreeNode:1", "id", 0, false, "TreeNode:1"));
    t.truth(maintainer::identity_add(x, d, key, "DraftRow:0", "id", 0));
    t.truth(maintainer::identity_add(x, e, key, "CargoRow:0", "id", 0, false, "PageId:12"));
    let ai = maintainer::identity_lookup(x, "wiki", key).record; let bi = maintainer::identity_lookup(x, "cargo", key).record;
    let ci = maintainer::identity_lookup(x, "official", key).record; let di = maintainer::identity_lookup(x, "draft", key).record; let ei = maintainer::identity_lookup(x, "cargo-new", key).record;
    t.equal(maintainer::identity_compare(x, ai, bi), maintainer::IdentityOwnerStatus.Conflict);
    t.equal(maintainer::identity_compare(x, ai, ci), maintainer::IdentityOwnerStatus.DistinctNamespaces);
    t.equal(maintainer::identity_compare(x, ai, di), maintainer::IdentityOwnerStatus.Unavailable);
    t.equal(maintainer::identity_compare(x, ai, ei), maintainer::IdentityOwnerStatus.Agreement);
    t.equal(maintainer::identity_lookup(x, "wiki", key).status, maintainer::IdentityStatus.Unique);
    t.is_false(maintainer::identity_add(x, a, key, "PageId:12", "another", 0, false, "PageId:13"));
    t.equal(maintainer::identity_compare(x, ai, bi), maintainer::IdentityOwnerStatus.Invalid);
}
fn test_contradictory_join_capture(t: Test&) {
    let q = "{\"action\":\"cargoquery\",\"tables\":\"quests=a,rewards=b\",\"fields\":\"a.id=q,b.reward_id=r,a._pageID=ap,b._pageID=bp\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let r = "{\"cargoquery\":[{\"title\":{\"q\":\"Q1\",\"r\":\"R1\",\"ap\":11,\"bp\":11}},{\"title\":{\"q\":\"Q2\",\"r\":\"R2\",\"ap\":12,\"bp\":13}}]}";
    let good = "{\"cargoquery\":[{\"title\":{\"q\":\"Q1\",\"r\":\"R1\",\"ap\":11,\"bp\":\"11\"}}]}";
    let qsha = source::sha256_hex(q); let rsha = source::sha256_hex(r); let gsha = source::sha256_hex(good);
    let cap = maintainer::CargoCapture { maintainer::corpus_site, "2026-01-01T00:00:00Z", qsha, rsha };
    let gc = maintainer::CargoCapture { cap.site, cap.captured_at, qsha, gsha };
    var x = maintainer::IdentityIndex {};
    t.is_false(maintainer::identity_cargo(x, "cargo", "contradictory capture", q, r, cap, "a.id", "Quest"));
    // A validated first row cannot escape a contradictory later row.
    t.equal(maintainer::identity_lookup(x, "cargo", "Quest:Q1").status, maintainer::IdentityStatus.Invalid);
    var y = maintainer::IdentityIndex {};
    t.truth(maintainer::identity_cargo(y, "cargo", "matching IDs", q, good, gc, "a.id", "Quest"));
    let m = maintainer::identity_lookup(y, "cargo", "Quest:Q1");
    t.equal(m.status, maintainer::IdentityStatus.Unique); if m.record >= 0 { t.equal(y.records[m.record].owner, "PageId:11"); }
}
