import maintainer from "..";
import game from "../../game";
import profiling from "../../profiling";
import source from "../../source";
import storage from "../../storage";
import formats from "../../formats";
import gems from "../../gems";
import std;
import testing;
import .maintainer_cargo_observed_helpers;
fn cargo_capture(t: Test&) { t.check(cargo_case()); }

fn audit_rejects_numeric_join_mismatch_even_at_zero_limit(t: Test&) {
    var c = maintainer::Corpus {}; var out = str("");
    let request = "{\"action\":\"cargoquery\",\"tables\":\"a,b\",\"fields\":\"a._pageID=left,b._pageID=right\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let query_sha = source::sha256_hex(request);
    let response = "{\"cargoquery\":[{\"title\":{\"left\":11,\"right\":\"11\"}},{\"title\":{\"left\":11,\"right\":\"12\"}}]}";
    let pin = source::sha256_hex(response); let cap = maintainer::CargoCapture { maintainer::corpus_site, "2026-01-01T00:00:00Z", query_sha, pin };
    t.check(!(maintainer::audit_cargo_capture(c, request, response, cap, "", "", 0, out))); t.equal(out.len, 0);
    let good = "{\"cargoquery\":[{\"title\":{\"left\":11,\"right\":\"11\"}}]}";
    let good_sha = source::sha256_hex(good); let confirmed = maintainer::CargoCapture { cap.site, cap.captured_at, query_sha, good_sha };
    t.check(maintainer::audit_cargo_capture(c, request, good, confirmed, "", "", 0, out));
    t.check(find(out, "\"matching_rows\":1,\"unobservable_rows\":0") >= 0);
}

fn row_decoder_without_stats_still_checks_numeric_joins(t: Test&) {
    let tables = [maintainer::CargoAlias { "a", "a" }, maintainer::CargoAlias { "b", "b" }];
    let columns = [maintainer::CargoColumn { 0, "_pageID", "left" }, maintainer::CargoColumn { 1, "_pageID", "right" }];
    let joins = [maintainer::CargoJoin { 0, "_pageID", 1, "_pageID" }];
    let raw = "{\"cargoquery\":[{\"title\":{\"left\":1,\"right\":2}}]}";
    var consumed = 0;
    let valid, rows, warned, continued = maintainer::cargo_capture_rows(raw, tables, columns, 2, joins) { ordinal, values, arena, pids => consumed++; true };
    t.check(!(valid)); t.equal(consumed, 0);
}
