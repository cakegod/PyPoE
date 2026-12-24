import formats from "../../formats";
import gems from "../../gems";
import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import storage from "../../storage";
import source from "../../source";
import std;
import json;
import dictionary;
import testing from "../../../tools/vendor/goose-test/testing";

fn archive_row(out: u8[>..]&, id: i64, title: u8[:], rev: i64, body: u8[:]) {
    format(out, "{\"page_id\":", id, ",\"title\":"); json::format_string(out, title);
    format(out, ",\"namespace\":0,\"revision\":", rev, ",\"model\":\"wikitext\",\"server_time\":\"2026-01-01T00:00:00Z\",\"text\":");
    json::format_string(out, body); out.append("}\n");
}
fn api_current(id: i64, title: u8[:], rev: i64, body: u8[:], stamp: u8[:] = "2026-01-02T00:01:00Z") -> u8[>..] {
    var out = str("{\"batchcomplete\":true,\"curtimestamp\":\"2026-01-02T01:00:00Z\",\"query\":{\"pages\":[{\"pageid\":", id, ",\"title\":");
    json::format_string(out, title); format(out, ",\"ns\":0,\"lastrevid\":", rev, ",\"revisions\":[{\"revid\":", rev, ",\"timestamp\":");
    json::format_string(out, stamp); out.append(",\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":"); json::format_string(out, body); out.append("}}}]}]}}"); return out;
}
fn refresh_plan(body: u8[:], timestamp: u8[:] = "2026-01-02T00:01:00Z", newrev: i64 = 21) -> u8[>..] {
    var raw = str("{\"format\":\"maintainer.refresh_discovery.v1\",\"site\":\"https://www.poe2wiki.net/api.php\",\"site_binding\":\"declared\",\"retention_continuity\":\"not_established\",\"complete_namespace_claim\":false,\"publish_authorized\":false,\"window_gap\":false,\"older_window\":false,\"window_start\":\"2026-01-01T00:00:00Z\",\"window_end\":\"2026-01-02T01:00:00Z\",\"prior_cursor\":{\"through\":\"2026-01-01T00:00:00Z\",\"rcid\":10},\"next_cursor\":{\"through\":\"2026-01-02T01:00:00Z\",\"rcid\":11},\"capture_sha256\":[\"", source::sha256_hex("capture"), "\"],\"coverage\":{\"terminal_response\":true,\"included_tasks\":1,\"omitted_tasks\":0},\"tasks\":[{\"pageid\":2,\"prior_pageid\":2,\"prior_revision\":20,\"prior_namespace\":0,\"prior_title\":\"B\",\"prior_content_sha256\":\"", source::sha256_hex(body), "\",\"last_observed_title\":\"B\",\"last_observed_namespace\":0,\"last_observed_move_target\":null,\"move_target_namespace\":null,\"highest_observed_revision\":", newrev, ",\"status\":\"refresh_revision\",\"event_kinds\":[\"edit\"],\"first_observed_timestamp\":\"2026-01-02T00:01:00Z\",\"last_observed_timestamp\":\"2026-01-02T00:03:00Z\",\"highest_revision_timestamp\":");
    json::format_string(raw, timestamp); raw.append(",\"first_rcid\":11,\"last_rcid\":11,\"review_only\":true,\"generation_chain_ok\":true,\"generation_eligible\":true}]}"); return raw;
}
fn test_generation_replay_and_selection(t: Test&) {
    var archived = str(""); archive_row(archived, 1, "A", 10, "[[Alpha]]"); archive_row(archived, 2, "B", 20, "old B"); archive_row(archived, 3, "C", 30, "third");
    let changed = api_current(2, "B", 21, "new B");
    var db = maintainer::Corpus {}; var prior = maintainer::ActiveGeneration { active: db };
    t.truth(maintainer::generation_add_source(prior, archived, maintainer::CorpusFormat.JsonLines, source::sha256_hex(archived)));
    t.truth(maintainer::generation_seal(prior));
    var new_db = maintainer::Corpus {}; var captured = maintainer::ActiveGeneration { active: new_db };
    t.truth(maintainer::generation_add_changed_source(captured, changed, maintainer::CorpusFormat.Api, source::sha256_hex(changed)));
    t.truth(maintainer::generation_seal(captured));
    let plan = refresh_plan("old B");
    var active_db = maintainer::Corpus {}; var active = maintainer::ActiveGeneration { active: active_db };
    t.truth(maintainer::generation_apply(prior, captured, plan, source::sha256_hex(plan), active));
    t.equal(active.active.pages.len, 3); t.equal(active.sources.len, 2); t.equal(active.sources[0].rows, 3); t.equal(active.sources[0].selected, 2);
    t.equal(active.active.pages[1].revision, 21); t.equal(active.active.pages[1].latest, 21);
    var manifest = str(""); t.truth(maintainer::generation_manifest(active, manifest));
    var reopen_db = maintainer::Corpus {}; var reopen = maintainer::ActiveGeneration { active: reopen_db };
    t.truth(maintainer::generation_load_manifest(reopen, manifest)); t.is_false(reopen.ready);
    var untouched = str("keep"); t.is_false(maintainer::generation_manifest(reopen, untouched)); t.equal(untouched[..], "keep");
    t.truth(maintainer::generation_verify_source(reopen, archived, maintainer::CorpusFormat.JsonLines, source::sha256_hex(archived)));
    t.is_false(maintainer::generation_seal(reopen));
    t.truth(maintainer::generation_verify_source(reopen, changed, maintainer::CorpusFormat.Api, source::sha256_hex(changed)));
    t.truth(maintainer::generation_seal(reopen)); var rebuilt = str(""); t.truth(maintainer::generation_manifest(reopen, rebuilt)); t.equal(rebuilt[..], manifest[..]);
    var seen = str("");
    t.truth(maintainer::generation_source_pages(reopen, archived, maintainer::CorpusFormat.JsonLines, source::sha256_hex(archived)) { index, title, ns, id, latest, revision, model, content, offset, length =>
        format(seen, title, ":", revision, ":", content, "\n"); t.truth(offset >= 0 && length > 0);
    });
    t.truth(maintainer::generation_source_pages(reopen, changed, maintainer::CorpusFormat.Api, source::sha256_hex(changed)) { index, title, ns, id, latest, revision, model, content, offset, length =>
        format(seen, title, ":", revision, ":", content, "\n"); t.equal(offset, -1); t.equal(length, 0);
    });
    t.equal(seen[..], "A:10:[[Alpha]]\nC:30:third\nB:21:new B\n");
    // Wrong source size/digest and wrong declared prior/timestamp are holds.
    var tampered = str(archived); let at = find(tampered, "old B"); tampered[at] = 'x';
    t.is_false(maintainer::generation_source_pages(reopen, tampered, maintainer::CorpusFormat.JsonLines, source::sha256_hex(archived)) { index, title, ns, id, latest, revision, model, content, offset, length => abort("unexpected replay"); });
    let wrong_body = refresh_plan("wrong"); let wrong_time = refresh_plan("old B", "2026-01-02T00:02:00Z");
    var wrong_db = maintainer::Corpus {}; var wrong_result = maintainer::ActiveGeneration { active: wrong_db };
    t.is_false(maintainer::generation_apply(prior, captured, wrong_body, source::sha256_hex(wrong_body), wrong_result));
    t.is_false(maintainer::generation_apply(prior, captured, wrong_time, source::sha256_hex(wrong_time), wrong_result)); t.is_false(wrong_result.ready);
}
fn test_generation_repin_does_not_verify_hidden(t: Test&) {
    let api = api_current(2, "B", 21, "new B"); let normal = str("{\"innocuousX\":false,", api[1..]); let hidden = str("{\"suppressed\":false,", api[1..]);
    t.equal(normal.len, hidden.len);
    var db = maintainer::Corpus {}; var g = maintainer::ActiveGeneration { active: db };
    t.truth(maintainer::generation_add_source(g, normal, maintainer::CorpusFormat.Api, source::sha256_hex(normal))); t.truth(maintainer::generation_seal(g));
    var manifest = str(""); t.truth(maintainer::generation_manifest(g, manifest));
    let at = maintainer::generation_header; manifest[at..at + 32].copy_from(source::sha256_bytes(hidden));
    manifest[manifest.len - 32..].copy_from(source::sha256_bytes(manifest[..manifest.len - 32]));
    var bad_db = maintainer::Corpus {}; var bad = maintainer::ActiveGeneration { active: bad_db }; t.truth(maintainer::generation_load_manifest(bad, manifest));
    t.is_false(maintainer::generation_verify_source(bad, hidden, maintainer::CorpusFormat.Api, source::sha256_hex(hidden))); t.is_false(maintainer::generation_seal(bad));
    t.is_false(bad.sources[0].verified);
    var bad_changed_db = maintainer::Corpus {}; var bad_changed = maintainer::ActiveGeneration { active: bad_changed_db };
    t.is_false(maintainer::generation_add_changed_source(bad_changed, hidden, maintainer::CorpusFormat.Api, source::sha256_hex(hidden)));
}

fn test_generation_uses_real_overlap_discovery(t: Test&) {
    var base = str(""); archive_row(base, 2, "B", 20, "old B");
    var prior_db = maintainer::Corpus {}; var prior = maintainer::ActiveGeneration { active: prior_db };
    t.truth(maintainer::generation_add_source(prior, base, maintainer::CorpusFormat.JsonLines, source::sha256_hex(base)));
    t.truth(maintainer::generation_seal(prior));
    // The overlap predates the advisory timestamp/RCID watermark but contains
    // a previously unseen revision newer than the exactly pinned prior page.
    let raw = "{\"query\":{\"recentchanges\":[{\"type\":\"edit\",\"ns\":0,\"title\":\"B\",\"pageid\":2,\"rcid\":9,\"revid\":21,\"old_revid\":20,\"timestamp\":\"2026-01-02T00:01:00Z\"}]}}";
    let window = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:00:00Z", "2026-01-02T01:00:00Z",
          maintainer::ChangeCursor { "2026-01-02T00:30:00Z", 50 } };
    let batches = [maintainer::ChangeBatch { raw: raw }]; var plan = str("");
    t.truth(maintainer::plan_recent_changes(prior.active, window, batches, 100, 65536, plan));
    t.truth(find(plan, "\"generation_eligible\":true") >= 0); t.truth(find(plan, "\"highest_observed_revision\":21") >= 0);
    var capture_db = maintainer::Corpus {}; var capture = maintainer::ActiveGeneration { active: capture_db };
    let changed = api_current(2, "B", 21, "new B");
    t.truth(maintainer::generation_add_changed_source(capture, changed, maintainer::CorpusFormat.Api, source::sha256_hex(changed)));
    t.truth(maintainer::generation_seal(capture));
    var next_db = maintainer::Corpus {}; var next = maintainer::ActiveGeneration { active: next_db };
    t.truth(maintainer::generation_apply(prior, capture, plan, source::sha256_hex(plan), next));
    t.equal(next.sources.len, 1); t.equal(next.active.pages.len, 1); t.equal(next.active.pages[0].revision, 21);
    t.equal(next.sources[0].digest, source::sha256_bytes(changed));
}

fn test_generation_preserves_observed_revision_monotonicity(t: Test&) {
    var old = api_current(2, "B", 20, "old B"); let at = find(old, "\"lastrevid\":20"); old[at + "\"lastrevid\":".len] = '3';
    var db = maintainer::Corpus {}; var prior = maintainer::ActiveGeneration { active: db };
    t.truth(maintainer::generation_add_source(prior, old, maintainer::CorpusFormat.Api, source::sha256_hex(old))); t.truth(maintainer::generation_seal(prior)); t.equal(prior.active.pages[0].latest, 30);
    let changed = api_current(2, "B", 21, "new B"); var captured_db = maintainer::Corpus {}; var captured = maintainer::ActiveGeneration { active: captured_db };
    t.truth(maintainer::generation_add_changed_source(captured, changed, maintainer::CorpusFormat.Api, source::sha256_hex(changed))); t.truth(maintainer::generation_seal(captured));
    let plan = refresh_plan("old B"); var next_db = maintainer::Corpus {}; var next = maintainer::ActiveGeneration { active: next_db };
    t.is_false(maintainer::generation_apply(prior, captured, plan, source::sha256_hex(plan), next)); t.is_false(next.ready); t.equal(next.active.pages.len, 0);
    // Equality with the previously observed latest is a valid transition.
    let current = api_current(2, "B", 30, "current B"); var current_db = maintainer::Corpus {}; var current_capture = maintainer::ActiveGeneration { active: current_db };
    t.truth(maintainer::generation_add_changed_source(current_capture, current, maintainer::CorpusFormat.Api, source::sha256_hex(current))); t.truth(maintainer::generation_seal(current_capture));
    let current_plan = refresh_plan("old B", "2026-01-02T00:01:00Z", 30);
    t.truth(maintainer::generation_apply(prior, current_capture, current_plan, source::sha256_hex(current_plan), next)); t.equal(next.active.pages[0].revision, 30);
}
fn test_generation_rejects_reassigned_retired_revision(t: Test&) {
    var base = str(""); archive_row(base, 1, "A", 100, "old A"); archive_row(base, 2, "B", 10, "old B");
    var db = maintainer::Corpus {}; var prior = maintainer::ActiveGeneration { active: db };
    t.truth(maintainer::generation_add_source(prior, base, maintainer::CorpusFormat.JsonLines, source::sha256_hex(base))); t.truth(maintainer::generation_seal(prior));
    let a = api_current(1, "A", 110, "new A"); let b = api_current(2, "B", 100, "new B"); let start = find(b, "\"pages\":[") + "\"pages\":[".len;
    let both = str(a[..a.len - 3], ",", b[start..]); var fresh_db = maintainer::Corpus {}; var fresh = maintainer::ActiveGeneration { active: fresh_db };
    t.truth(maintainer::generation_add_changed_source(fresh, both, maintainer::CorpusFormat.Api, source::sha256_hex(both))); t.truth(maintainer::generation_seal(fresh));
    let raw = "{\"query\":{\"recentchanges\":[{\"type\":\"edit\",\"ns\":0,\"title\":\"A\",\"pageid\":1,\"rcid\":11,\"revid\":110,\"old_revid\":100,\"timestamp\":\"2026-01-02T00:01:00Z\"},{\"type\":\"edit\",\"ns\":0,\"title\":\"B\",\"pageid\":2,\"rcid\":12,\"revid\":100,\"old_revid\":10,\"timestamp\":\"2026-01-02T00:01:00Z\"}]}}";
    let window = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:00:00Z", "2026-01-02T01:00:00Z", maintainer::ChangeCursor { "2026-01-01T00:00:00Z", 10 } };
    let batches = [maintainer::ChangeBatch { raw: raw }]; var plan = str(""); t.truth(maintainer::plan_recent_changes(prior.active, window, batches, 100, 65536, plan));
    t.truth(find(plan, "\"generation_eligible\":true") >= 0);
    var next_db = maintainer::Corpus {}; var next = maintainer::ActiveGeneration { active: next_db };
    t.is_false(maintainer::generation_apply(prior, fresh, plan, source::sha256_hex(plan), next)); t.is_false(next.ready); t.equal(next.active.pages.len, 0);
}
