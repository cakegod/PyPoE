import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

let query = "{\"action\":\"cargoquery\",\"tables\":\"items\",\"fields\":\"items._pageID=pid,items.metadata_id=value\",\"limit\":10,\"where\":\"items._pageID IN (11)\"}";
let result = "{\"cargoquery\":[{\"title\":{\"pid\":\"11\",\"value\":\"Metadata/Items/A\"}}]}";
let source_page = "{\"query\":{\"pages\":[{\"pageid\":11,\"ns\":0,\"title\":\"Alpha\",\"revisions\":[{\"revid\":10,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{Item}}\"}}}]}]}}";
let wiki = "Page:Alpha\trevision\t=10\nPage:Alpha\tgame dependency metadata_id\tItem:Metadata/Items/A\nPage:Alpha\tgame identity unresolved\t=missing variant\n";
let ev = "Page:Alpha\trevision\t=10\tAlpha\t10\t0\tdirect\nPage:Alpha\tgame dependency metadata_id\tItem:Metadata/Items/A\tAlpha\t10\t1\tdirect\nPage:Alpha\tgame identity unresolved\t=missing variant\tAlpha\t10\t1\tunresolved\n";
fn cargo_case() -> bool {
    var c = maintainer::Corpus {}; if c.corpus_add(maintainer::corpus_site, source_page) != maintainer::CorpusResult.Added { return false; }
    let qsha = source::sha256_hex(query); let rsha = source::sha256_hex(result);
    let cap = maintainer::CargoCapture { maintainer::corpus_site, "2026-01-01T00:00:00Z", qsha, rsha };
    var out = str("");
    if !maintainer::audit_cargo_capture(c, query, result, cap, wiki, ev, 1, out) ||
        find(out, "\"returned_rows\":1,\"emitted_rows\":1") < 0 ||
        find(out, "\"exact_identity_claims\":0,\"identity_held\":true") < 0 ||
        find(out, "\"same_name_selected_field_text_match\":true") < 0 { return false; }
    for bad in ["{\"cargoquery\":[{\"title\":{\"pid\":11}}]}", "{\"cargoquery\":[{\"title\":{\"pid\":0,\"value\":null}}]}",
        "{\"cargoquery\":[{\"title\":{\"pid\":11,\"value\":null,\"value\":1}}]}"] {
        let sha = source::sha256_hex(bad); let wrong = maintainer::CargoCapture { cap.site, cap.captured_at, qsha, sha }; var rejected = str("");
        if maintainer::audit_cargo_capture(c, query, bad, wrong, wiki, ev, 0, rejected) || rejected.len != 0 { return false; }
    }
    return true;
}
fn test_cargo_capture(t: Test&) { t.truth(cargo_case()); }

fn test_audit_rejects_numeric_join_mismatch_even_at_zero_limit(t: Test&) {
    var c = maintainer::Corpus {}; var out = str("");
    let request = "{\"action\":\"cargoquery\",\"tables\":\"a,b\",\"fields\":\"a._pageID=left,b._pageID=right\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let query_sha = source::sha256_hex(request);
    let response = "{\"cargoquery\":[{\"title\":{\"left\":11,\"right\":\"11\"}},{\"title\":{\"left\":11,\"right\":\"12\"}}]}";
    let pin = source::sha256_hex(response); let cap = maintainer::CargoCapture { maintainer::corpus_site, "2026-01-01T00:00:00Z", query_sha, pin };
    t.is_false(maintainer::audit_cargo_capture(c, request, response, cap, "", "", 0, out)); t.equal(out.len, 0);
    let good = "{\"cargoquery\":[{\"title\":{\"left\":11,\"right\":\"11\"}}]}";
    let good_sha = source::sha256_hex(good); let confirmed = maintainer::CargoCapture { cap.site, cap.captured_at, query_sha, good_sha };
    t.truth(maintainer::audit_cargo_capture(c, request, good, confirmed, "", "", 0, out));
    t.truth(find(out, "\"matching_rows\":1,\"unobservable_rows\":0") >= 0);
}

fn test_row_decoder_without_stats_still_checks_numeric_joins(t: Test&) {
    let tables = [maintainer::CargoAlias { "a", "a" }, maintainer::CargoAlias { "b", "b" }];
    let columns = [maintainer::CargoColumn { 0, "_pageID", "left" }, maintainer::CargoColumn { 1, "_pageID", "right" }];
    let joins = [maintainer::CargoJoin { 0, "_pageID", 1, "_pageID" }];
    let raw = "{\"cargoquery\":[{\"title\":{\"left\":1,\"right\":2}}]}";
    var consumed = 0;
    let valid, rows, warned, continued = maintainer::cargo_capture_rows(raw, tables, columns, 2, joins) { ordinal, values, arena, pids => consumed++; true };
    t.is_false(valid); t.equal(consumed, 0);
}
