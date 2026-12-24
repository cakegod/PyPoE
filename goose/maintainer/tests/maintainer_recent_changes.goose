import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

let window = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z", maintainer::ChangeCursor { "2026-01-01T00:00:00Z", 0 } };
let event = "{\"query\":{\"recentchanges\":[{\"rcid\":1,\"pageid\":1,\"type\":\"new\",\"ns\":0,\"title\":\"Alpha\",\"timestamp\":\"2026-01-01T00:01:00Z\",\"revid\":10,\"old_revid\":0}]}}";
fn test_recent_change_plan(t: Test&) {
    var out = str("");
    let rows = [maintainer::ChangeBatch { raw: event }];
    t.truth(maintainer::plan_recent_changes(null, window, rows, 100, 65536, out));
    t.truth(find(out, "\"generation_eligible\":true") >= 0);
    t.truth(find(out, "\"next_cursor\":{\"through\":\"2026-01-01T01:00:00Z\",\"rcid\":1}") >= 0);
    let at = find(event, "\"rcid\""); let hidden = str(event[..at], "\"titlehidden\":false,", event[at..]);
    let hidden_rows = [maintainer::ChangeBatch { raw: hidden }];
    out.clear();
    t.truth(maintainer::plan_recent_changes(null, window, hidden_rows, 100, 65536, out));
    t.truth(find(out, "\"generation_eligible\":false") >= 0);
    t.truth(find(out, "Alpha") < 0);
    out.clear();
    t.is_false(maintainer::plan_recent_changes(null, window, rows, 100, 512, out));
    t.equal(out.len, 0);
}
fn test_late_event_before_cursor_is_not_discarded(t: Test&) {
    let later = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z", maintainer::ChangeCursor { "2026-01-01T00:05:00Z", 5 } };
    let rows = [maintainer::ChangeBatch { raw: event }]; var out = str("");
    t.truth(maintainer::plan_recent_changes(null, later, rows, 100, 65536, out));
    t.truth(find(out, "\"included_tasks\":1") >= 0);
    t.truth(find(out, "\"prior_boundary_events\":1") >= 0);
    t.truth(find(out, "\"generation_eligible\":true") >= 0);
}
fn test_old_revision_move_delete_and_monotonic_cursor(t: Test&) {
    let old_page = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"revisions\":[{\"revid\":10,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"old\"}}}]}]}}";
    var c = maintainer::Corpus {};
    t.equal(c.corpus_add(maintainer::corpus_site, old_page), maintainer::CorpusResult.Added);
    let later = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z", maintainer::ChangeCursor { "2026-01-01T00:05:00Z", 5 } };
    let rows = [maintainer::ChangeBatch { raw: event }]; var out = str("");
    t.truth(maintainer::plan_recent_changes(c, later, rows, 100, 65536, out));
    t.truth(find(out, "observed_revision_already_captured_or_newer") >= 0);
    t.truth(find(out, "\"generation_eligible\":false") >= 0);
    t.truth(find(out, "\"next_cursor\":{\"through\":\"2026-01-01T01:00:00Z\",\"rcid\":5}") >= 0);
    let logs = "{\"query\":{\"recentchanges\":[{\"rcid\":6,\"pageid\":1,\"ns\":0,\"title\":\"Alpha\",\"type\":\"log\",\"logtype\":\"move\",\"timestamp\":\"2026-01-01T00:06:00Z\",\"logparams\":{\"target_title\":\"Beta\"}},{\"rcid\":7,\"pageid\":0,\"ns\":0,\"title\":\"Deleted\",\"type\":\"log\",\"logtype\":\"delete\",\"timestamp\":\"2026-01-01T00:07:00Z\"}]}}";
    let log_rows = [maintainer::ChangeBatch { raw: logs }]; out.clear();
    t.truth(maintainer::plan_recent_changes(c, later, log_rows, 100, 65536, out));
    t.truth(find(out, "\"included_tasks\":2") >= 0);
    t.truth(find(out, "hold_unresolved_event_or_revision_chain") >= 0);
    t.truth(find(out, "\"generation_eligible\":true") < 0);
    let gapped = maintainer::ChangeWindow { maintainer::corpus_site, "2026-01-01T00:06:00Z", "2026-01-01T01:00:00Z", later.prior };
    out.clear(); t.truth(maintainer::plan_recent_changes(c, gapped, log_rows, 100, 65536, out));
    t.truth(find(out, "\"window_gap\":true") >= 0);
    t.truth(find(out, "\"next_cursor\":null") >= 0);
}
