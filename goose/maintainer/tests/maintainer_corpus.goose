import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import json;
import dictionary;
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn api_page(id: i64, title: u8[:], ns: i64, rev: i64, model: u8[:], content: u8[:], latest: i64 = 0) -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[{\"pageid\":", id, ",\"title\":");
    json::format_string(out, title); format(out, ",\"ns\":", ns);
    if latest != 0 { format(out, ",\"lastrevid\":", latest); }
    format(out, ",\"revisions\":[{\"revid\":", rev, ",\"slots\":{\"main\":{\"contentmodel\":");
    json::format_string(out, model); out.append(",\"content\":"); json::format_string(out, content); out.append("}}}]}]}}");
    return out;
}
fn test_corpus_capture(t: Test&) {
    var c = maintainer::Corpus {};
    let page = api_page(7, "Template:Foo", 10, 17, "wikitext", "{{Item}}\n", 18);
    t.equal(c.corpus_add(maintainer::corpus_site, page), maintainer::CorpusResult.Added);
    t.equal(c.pages.len, 1);
    let p = c.pages[0];
    t.equal(p.id, 7); t.equal(p.revision, 17); t.equal(p.latest, 18);
    t.equal(c.corpus_title(p), "Template:Foo"); t.equal(c.corpus_model(p), "wikitext");
    t.equal(p.digest, source::sha256_bytes("{{Item}}\n"));
    t.equal(c.corpus_add(maintainer::corpus_site, page), maintainer::CorpusResult.DuplicateBatch);
    t.equal(c.corpus_add("https://www.poewiki.net/api.php", page), maintainer::CorpusResult.WrongSite);
    t.equal(c.pages.len, 1);
    let overlap = api_page(7, "Template:Foo", 10, 17, "wikitext", "{{Item}}\n", 19);
    t.equal(c.corpus_add(maintainer::corpus_site, overlap), maintainer::CorpusResult.Overlap);
    let broken = api_page(7, "Template:Foo", 10, 17, "wikitext", "changed!");
    t.equal(c.corpus_add(maintainer::corpus_site, broken), maintainer::CorpusResult.Conflict);
    t.equal(c.pages.len, 1);
    var d = maintainer::Corpus {};
    t.equal(d.corpus_add(maintainer::corpus_site, page, maintainer::CorpusFormat.Api, c), maintainer::CorpusResult.Reused);
    t.equal(d.pages[0].digest, p.digest);
    t.equal(d.corpus_title(d.pages[0]), "Template:Foo");
}

fn append_inventory(out: u8[>..]&, id: i64, title: u8[:], ns: i64, rev: i64, comma: bool = false) {
    if comma { out.push(','); }
    format(out, "{\"pageid\":", id, ",\"ns\":", ns, ",\"title\":"); json::format_string(out, title);
    format(out, ",\"lastrevid\":", rev, "}");
}
fn inventory_two() -> u8[>..] {
    var out = str("{\"query\":{\"pages\":[");
    append_inventory(out, 1, "Alpha", 0, 10); append_inventory(out, 2, "Beta", 0, 11, true);
    out.append("]}}"); return out;
}

fn test_corpus_inventory_coverage(t: Test&) {
    var c = maintainer::Corpus {};
    t.equal(c.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 9, "wikitext", "old")), maintainer::CorpusResult.Added);
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, inventory_two(), [0]), maintainer::CorpusResult.Incomplete);
    t.equal(c.coverage[0].expected, 2); t.equal(c.coverage[0].matched, 0);
    t.equal(c.coverage[0].stale, 1); t.equal(c.coverage[0].missing, 1);
    t.is_false(c.corpus_complete_ns(0));
    var partial = str(""); c.corpus_manifest(partial);
    t.truth(find(partial, "\"complete_namespaces\":[]") >= 0);
    t.truth(find(partial, "\"coverage_basis\":\"declared_inventory_checked\"") >= 0);
    // Disjoint additions invalidate earlier coverage; failed additions do not.
    t.equal(c.corpus_add(maintainer::corpus_site, api_page(2, "Beta", 0, 11, "wikitext", "beta")), maintainer::CorpusResult.Added);
    t.is_false(c.has_inventory);
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, inventory_two(), [0]), maintainer::CorpusResult.Incomplete);
    t.equal(c.coverage[0].matched, 1); t.equal(c.coverage[0].stale, 1);
    let digest = c.inventory_digest;
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, "{\"continue\":{\"gapcontinue\":\"Next\"},\"query\":{\"pages\":[]}}", [0]), maintainer::CorpusResult.Invalid);
    t.equal(c.inventory_digest, digest);
    t.equal(c.coverage[0].matched, 1);
    var complete = maintainer::Corpus {};
    let a = api_page(1, "Alpha", 0, 10, "wikitext", "new", 12);
    let b = api_page(2, "Beta", 0, 11, "wikitext", "beta");
    t.equal(complete.corpus_add(maintainer::corpus_site, a), maintainer::CorpusResult.Added);
    t.equal(complete.corpus_add(maintainer::corpus_site, b), maintainer::CorpusResult.Added);
    t.equal(complete.corpus_verify_inventory(maintainer::corpus_site, inventory_two(), [0, 10]), maintainer::CorpusResult.Complete);
    t.truth(complete.corpus_complete_ns(0)); t.truth(complete.corpus_complete_ns(10));
    t.is_false(complete.corpus_complete_ns(828)); t.equal(complete.coverage[0].historical, 1);
    t.equal(complete.coverage[1].expected, 0);
    var wrong = str("{\"query\":{\"pages\":[");
    append_inventory(wrong, 1, "Template:Moved", 10, 10);
    wrong.append("]}}");
    t.equal(complete.corpus_verify_inventory(maintainer::corpus_site, wrong, [0, 10]), maintainer::CorpusResult.Incomplete);
    t.equal(complete.coverage[0].unexpected, 2); t.equal(complete.coverage[1].identity_mismatch, 1);
}

fn test_corpus_manifest_and_reuse(t: Test&) {
    let a = api_page(1, "Alpha", 0, 10, "wikitext", "new");
    let b = api_page(2, "Beta", 0, 11, "wikitext", "β\n");
    var left = maintainer::Corpus {}; var right = maintainer::Corpus {};
    t.equal(left.corpus_add(maintainer::corpus_site, a), maintainer::CorpusResult.Added);
    t.equal(left.corpus_add(maintainer::corpus_site, b), maintainer::CorpusResult.Added);
    t.equal(right.corpus_add(maintainer::corpus_site, b, maintainer::CorpusFormat.Api, left), maintainer::CorpusResult.Reused);
    t.equal(right.corpus_add(maintainer::corpus_site, a, maintainer::CorpusFormat.Api, left), maintainer::CorpusResult.Reused);
    t.equal(left.corpus_verify_inventory(maintainer::corpus_site, inventory_two(), [0, 10]), maintainer::CorpusResult.Complete);
    t.equal(right.corpus_verify_inventory(maintainer::corpus_site, inventory_two(), [10, 0]), maintainer::CorpusResult.Complete);
    var m = str(""); var n = str("");
    left.corpus_manifest(m); right.corpus_manifest(n); t.equal(m[..], n[..]);
    t.truth(find(m, "\"site_binding\":\"declared\"") >= 0); t.truth(find(m, "\"complete_namespaces\":[0,10]") >= 0);
    t.truth(find(m, source::sha256_hex("β\n")) >= 0);
    t.truth(find(m, source::sha256_hex(b)) >= 0);
    var rows: json::Node[>..] = []; var decoded = str("");
    let root, err = json::parse(m, rows, decoded);
    t.truth(root != null);
    let pages = json::member(root, "pages"); guard pages else { t.truth(false); return; }
    var prior_id = 0; var total = 0; var valid = true;
    json::each(pages) { p =>
        let id, ok = json::as_i64(json::member(p, "pageid"));
        let batch, batch_ok = json::as_i64(json::member(p, "batch"));
        let ordinal, ordinal_ok = json::as_i64(json::member(p, "source_ordinal"));
        if !ok || id <= prior_id || !batch_ok || batch < 0 || batch > 1 || !ordinal_ok || ordinal != 0 { valid = false; }
        prior_id = id; total++;
    };
    t.truth(valid); t.equal(total, 2);
}

fn test_corpus_delta_scope_and_conflict(t: Test&) {
    var before = maintainer::Corpus {}; var after = maintainer::Corpus {};
    t.equal(before.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 10, "wikitext", "old")), maintainer::CorpusResult.Added);
    t.equal(before.corpus_add(maintainer::corpus_site, api_page(2, "Beta", 0, 11, "wikitext", "beta")), maintainer::CorpusResult.Added);
    t.equal(before.corpus_verify_inventory(maintainer::corpus_site, inventory_two(), [0]), maintainer::CorpusResult.Complete);
    t.equal(after.corpus_add(maintainer::corpus_site, api_page(1, "Alpha moved", 0, 10, "wikitext", "old")), maintainer::CorpusResult.Added);
    var delta = str(""); before.corpus_delta(after, delta);
    t.truth(find(delta, "moved\t1\tAlpha\t0\t10\twikitext\t") >= 0);
    t.truth(find(delta, "unobserved\t2\tBeta\t0\t11\twikitext\t") >= 0);
    t.truth(find(delta, "absent_from_after_scope") < 0);
    var listing = str("{\"query\":{\"pages\":["); append_inventory(listing, 1, "Alpha moved", 0, 10); listing.append("]}}");
    t.equal(after.corpus_verify_inventory(maintainer::corpus_site, listing, [0]), maintainer::CorpusResult.Complete);
    delta.clear(); before.corpus_delta(after, delta);
    t.truth(find(delta, "absent_from_after_scope\t2") >= 0);
    var conflict = maintainer::Corpus {};
    t.equal(conflict.corpus_add(maintainer::corpus_site, api_page(17, "New", 0, 10, "wikitext", "fraudulent identity")), maintainer::CorpusResult.Added);
    delta.clear(); before.corpus_delta(conflict, delta);
    t.truth(find(delta, "conflict\t1\tAlpha") >= 0); t.truth(find(delta, "conflict\t17") >= 0);
    var stale = maintainer::Corpus {};
    t.equal(stale.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 9, "wikitext", "prior")), maintainer::CorpusResult.Added);
    delta.clear(); before.corpus_delta(stale, delta); t.truth(find(delta, "stale\t1") >= 0);
    var revision_only = maintainer::Corpus {};
    t.equal(revision_only.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 12, "wikitext", "old")), maintainer::CorpusResult.Added);
    delta.clear(); before.corpus_delta(revision_only, delta); t.truth(find(delta, "revision_only\t1") >= 0);
}

fn test_corpus_jsonl_and_atomic_rejection(t: Test&) {
    var c = maintainer::Corpus {};
    let jsonl = "{\"title\":\"Template:Capture\",\"page_id\":15,\"revision\":120,\"text\":\"Unicode β\\n\",\"server_time\":\"2026-01-01T00:00:00Z\",\"namespace\":10,\"model\":\"wikitext\",\"redirect\":false,\"modified\":\"\"}\n";
    t.equal(c.corpus_add(maintainer::corpus_site, jsonl, maintainer::CorpusFormat.JsonLines), maintainer::CorpusResult.Added);
    t.equal(c.pages[0].digest, source::sha256_bytes("Unicode β\n"));
    t.equal(c.pages[0].ordinal, 0);
    let second = "{\"title\":\"Template:Other\",\"page_id\":16,\"revision\":121,\"text\":\"abc\",\"server_time\":\"2026-01-01T00:00:00Z\",\"namespace\":10,\"model\":\"wikitext\"}\n";
    let duplicate = str(second, jsonl);
    t.equal(c.corpus_add(maintainer::corpus_site, duplicate, maintainer::CorpusFormat.JsonLines), maintainer::CorpusResult.Overlap);
    t.equal(c.pages.len, 1); t.equal(c.batches.len, 1);
    t.equal(c.corpus_add(maintainer::corpus_site, second[..second.len - 1], maintainer::CorpusFormat.JsonLines), maintainer::CorpusResult.Invalid);
    t.equal(c.pages.len, 1);
    let continued = "{\"continue\":{\"rvcontinue\":\"more\"},\"query\":{\"pages\":[]}}";
    t.equal(c.corpus_add(maintainer::corpus_site, continued), maintainer::CorpusResult.Invalid);
    let missing_pageid = "{\"query\":{\"pages\":[{\"ns\":0,\"title\":\"P\",\"revisions\":[{\"revid\":123,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"x\"}}}]}]}}";
    t.equal(c.corpus_add(maintainer::corpus_site, missing_pageid), maintainer::CorpusResult.Invalid);
    t.equal(c.corpus_add(maintainer::corpus_site, api_page(81, "Template:Foo", 0, 99, "wikitext", "x")), maintainer::CorpusResult.Invalid);
    t.equal(c.corpus_add(maintainer::corpus_site, api_page(81, "P", 0, 99, "wikitext", "x", 98)), maintainer::CorpusResult.Invalid);
    t.equal(c.corpus_add(maintainer::corpus_site, api_page(81, "P", 0, 120, "wikitext", "x")), maintainer::CorpusResult.Conflict);
    t.equal(c.pages.len, 1); t.equal(c.batches.len, 1);
}

fn test_corpus_inventory_ambiguity_and_legacy_parser(t: Test&) {
    var c = maintainer::Corpus {};
    let page = api_page(1, "Alpha", 0, 10, "wikitext", "content", 10);
    t.equal(c.corpus_add(maintainer::corpus_site, page), maintainer::CorpusResult.Added);
    let list = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"lastrevid\":10}]}}";
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, list, [0]), maintainer::CorpusResult.Complete);
    let digest = c.inventory_digest;
    // The content capture itself (including a reserialized copy) is not an
    // independent namespace inventory, regardless of its lastrevid fields.
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, page, [0]), maintainer::CorpusResult.Invalid);
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, str("\n", page), [0]), maintainer::CorpusResult.Invalid);
    let content_bearing = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"lastrevid\":10,\"slots\":{}}]}}";
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, content_bearing, [0]), maintainer::CorpusResult.Invalid);
    t.equal(c.inventory_digest, digest);
    t.equal(c.corpus_add(maintainer::corpus_site, page, maintainer::CorpusFormat.JsonLines), maintainer::CorpusResult.Conflict);
    t.equal(c.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 11, "wikitext", "changed")), maintainer::CorpusResult.Conflict);
    t.truth(c.corpus_complete_ns(0)); t.equal(c.inventory_digest, digest);
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, list, [0, 0]), maintainer::CorpusResult.Invalid);
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, list, [999]), maintainer::CorpusResult.Invalid);
    var duplicate = str("{\"query\":{\"pages\":[");
    append_inventory(duplicate, 1, "Alpha", 0, 10); append_inventory(duplicate, 2, "Beta", 0, 10, true); duplicate.append("]}}");
    t.equal(c.corpus_verify_inventory(maintainer::corpus_site, duplicate, [0]), maintainer::CorpusResult.Invalid);
    t.truth(c.corpus_complete_ns(0));
    let legacy = "{\"query\":{\"pages\":[{\"ns\":0,\"title\":\"Legacy\",\"revisions\":[{\"revid\":44,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"old\"}}}]}]}}";
    var callback = 0; var correct = false;
    t.truth(profiling::wiki_snapshot_pages(legacy, true) { title, ns, revision, model, content =>
        callback++; correct = title == "Legacy" && ns == 0 && revision == 44 && model == "wikitext" && content == "old";
    });
    t.equal(callback, 1); t.truth(correct);
    t.equal(c.corpus_add(maintainer::corpus_site, legacy), maintainer::CorpusResult.Invalid);
}

fn test_corpus_delta_observed_changes(t: Test&) {
    var old = maintainer::Corpus {}; var now = maintainer::Corpus {};
    t.equal(old.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 10, "wikitext", "old")), maintainer::CorpusResult.Added);
    t.equal(now.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 12, "wikitext", "new")), maintainer::CorpusResult.Added);
    t.equal(now.corpus_add(maintainer::corpus_site, api_page(2, "Beta", 0, 13, "wikitext", "beta")), maintainer::CorpusResult.Added);
    var d = str(""); old.corpus_delta(now, d);
    t.truth(find(d, "changed\t1\tAlpha") >= 0); t.truth(find(d, "newly_observed\t2") >= 0);
    let listing = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"lastrevid\":10}]}}";
    t.equal(old.corpus_verify_inventory(maintainer::corpus_site, listing, [0]), maintainer::CorpusResult.Complete);
    d.clear(); old.corpus_delta(now, d); t.truth(find(d, "absent_from_before_scope\t2") >= 0);
    var forged = maintainer::Corpus {};
    t.equal(forged.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 10, "wikitext", "different content same revision")), maintainer::CorpusResult.Added);
    d.clear(); old.corpus_delta(forged, d); t.truth(find(d, "conflict\t1") >= 0);
}

fn test_corpus_delta_historical_scopes(t: Test&) {
    var later = maintainer::Corpus {}; var earlier = maintainer::Corpus {};
    t.equal(later.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 20, "wikitext", "later", 20)), maintainer::CorpusResult.Added);
    t.equal(later.corpus_add(maintainer::corpus_site, api_page(2, "Beta", 0, 21, "wikitext", "beta", 21)), maintainer::CorpusResult.Added);
    var listing = str("{\"query\":{\"pages\":[");
    append_inventory(listing, 1, "Alpha", 0, 20); append_inventory(listing, 2, "Beta", 0, 21, true);
    listing.append("]}}");
    t.equal(later.corpus_verify_inventory(maintainer::corpus_site, listing, [0]), maintainer::CorpusResult.Complete);
    t.equal(earlier.corpus_add(maintainer::corpus_site, api_page(1, "Alpha", 0, 10, "wikitext", "earlier", 20)), maintainer::CorpusResult.Added);
    let older_listing = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"lastrevid\":10}]}}";
    t.equal(earlier.corpus_verify_inventory(maintainer::corpus_site, older_listing, [0]), maintainer::CorpusResult.Complete);
    t.equal(earlier.coverage[0].historical, 1);
    var d = str(""); later.corpus_delta(earlier, d);
    t.truth(find(d, "stale\t1\tAlpha\t0\t20") >= 0);
    t.truth(find(d, "absent_from_after_scope\t2") >= 0);
    t.truth(find(d, "removed_from_scope") < 0);
    d.clear(); earlier.corpus_delta(later, d);
    t.truth(find(d, "absent_from_before_scope\t2") >= 0);
    t.truth(find(d, "added_to_scope") < 0);
}

fn test_corpus_decoder_coordinates_and_visibility(t: Test&) {
    let body = "{\"page_id\":7,\"title\":\"Alpha\",\"namespace\":0,\"revision\":17,\"model\":\"wikitext\",\"text\":\"a\\nb\",\"server_time\":\"2026-01-01T00:00:00Z\"}";
    // Quote the supplied JSON exactly; decoded page content contains newline.
    let raw = str(body, "\n"); var n = 0;
    t.truth(maintainer::corpus_pages(raw, maintainer::CorpusFormat.JsonLines) { title, ns, id, latest, revision, model, content, offset, length =>
        n++; t.equal(title, "Alpha"); t.equal(ns, 0); t.equal(id, 7); t.equal(latest, 0); t.equal(revision, 17);
        t.equal(model, "wikitext"); t.equal(content, "a\nb"); t.equal(offset, 0); t.equal(length, raw.len);
    });
    t.equal(n, 1);
    var c = maintainer::Corpus {}; t.equal(c.corpus_add(maintainer::corpus_site, raw, maintainer::CorpusFormat.JsonLines), maintainer::CorpusResult.Added);
    t.equal(c.pages[0].lines, 2);
    for key in ["suppressed", "titlehidden", "revidhidden", "actionhidden", "loghidden", "texthidden", "contenthidden", "missing", "invalid"] {
        let hidden = str("{\"", key, "\":false,", body[1..], "\n");
        t.is_false(maintainer::corpus_pages(hidden, maintainer::CorpusFormat.JsonLines) { title, ns, id, latest, revision, model, content, offset, length => n++; });
    }
    let api = api_page(7, "Alpha", 0, 17, "wikitext", "a\nb", 17);
    t.truth(maintainer::corpus_pages(api, maintainer::CorpusFormat.Api) { title, ns, id, latest, revision, model, content, offset, length =>
        n++; t.equal(offset, -1); t.equal(length, 0); t.equal(latest, 17);
    });
    for key in ["suppressed", "errors", "warning"] {
        let hidden_api = str("{\"", key, "\":false,", api[1..]);
        t.is_false(maintainer::corpus_pages(hidden_api, maintainer::CorpusFormat.Api) { title, ns, id, latest, revision, model, content, offset, length => n++; });
    }
    t.is_false(maintainer::corpus_pages(body, maintainer::CorpusFormat.JsonLines) { title, ns, id, latest, revision, model, content, offset, length => n++; });
    t.equal(n, 2);
}
