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
import .maintainer_cargo_query_plan_helpers;
fn item_query_and_literal_safety(t: Test&) {
    var c = maintainer::Corpus {}; var out = str("");
    t.check(query_observed(c, item_intent, item_request, item_response, out));
    t.check(find(out, "\"status\":\"validation_request_sample_key_checked\"") >= 0);
    t.check(find(out, "\"where\":\"i.class_id='Bow'\"") >= 0);
    t.check(find(out, "\"order_by\":\"i.metadata_id ASC\"") >= 0);
    t.check(find(out, "\"rows\":") < 0); // plan is not a row export
    let bad = "{\"tables\":[{\"table\":\"items\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.metadata_id\",\"as\":\"id\"}],\"filters\":[{\"field\":\"i.metadata_id\",\"op\":\"eq\",\"value\":\"x' OR 1=1 --\"}]}";
    out.clear();
    t.check(!(query_observed(c, bad, item_request, item_response, out))); t.equal(out.len, 0);
    let duplicate = "{\"cargoquery\":[{\"title\":{\"id\":\"A\",\"name\":\"A\",\"cls\":\"Bow\"}},{\"title\":{\"id\":\"A\",\"name\":\"B\",\"cls\":\"Bow\"}}]}";
    t.check(query_observed(c, item_intent, item_request, duplicate, out));
    t.check(find(out, "\"status\":\"duplicate_observed_key\"") >= 0);
    t.check(find(out, "\"sample_key_checked\":false") >= 0);
    let empty = "{\"cargoquery\":[]}"; out.clear(); t.check(query_observed(c, item_intent, item_request, empty, out));
    t.check(find(out, "\"request\":null") >= 0);
}
fn quest_join_observation_and_discovery(t: Test&) {
    let intent = "{\"tables\":[{\"table\":\"quests\",\"alias\":\"q\"},{\"table\":\"rewards\",\"alias\":\"r\"}],\"select\":[{\"field\":\"q.id\",\"as\":\"quest\"},{\"field\":\"r.reward_id\",\"as\":\"reward\"}],\"joins\":[{\"left\":\"q._pageID\",\"right\":\"r._pageID\"}],\"row_key\":[\"quest\",\"reward\"]}";
    let query = "{\"action\":\"cargoquery\",\"tables\":\"quests=a,rewards=b\",\"fields\":\"a.id=q,b.reward_id=r,a._pageID=left_pid,b._pageID=right_pid\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let response = "{\"cargoquery\":[{\"title\":{\"q\":\"Q1\",\"r\":\"R1\",\"left_pid\":11,\"right_pid\":\"11\"}},{\"title\":{\"q\":\"Q1\",\"r\":\"R2\",\"left_pid\":12,\"right_pid\":12}}]}";
    var c = maintainer::Corpus {}; var out = str("");
    t.check(query_observed(c, intent, query, response, out));
    t.check(find(out, "\"status\":\"paired_join_in_captured_request\"") >= 0);
    t.check(find(out, "\"join_on\":\"q._pageID=r._pageID\"") >= 0);
    t.check(find(out, "\"sample_key_checked\":true") >= 0);
    t.check(find(out, "\"raw_numeric_matching_rows\":2,\"raw_numeric_unobservable_rows\":0") >= 0);
    let mismatched = "{\"action\":\"cargoquery\",\"tables\":\"quests=a,rewards=b\",\"fields\":\"a.id=q,b.reward_id=r,a._pageID=left_pid,b._pageID=right_pid\",\"join_on\":\"a.id=b.quest_id\",\"limit\":5}";
    out.clear(); t.check(query_observed(c, intent, mismatched, response, out));
    t.check(find(out, "\"status\":\"unverified_join_pair\"") >= 0);
    t.check(find(out, "\"request\":null") >= 0);
    out.clear(); t.check(query_observed(c, "{\"tables\":[],\"discover_limit\":3}", query, response, out));
    t.check(find(out, "\"status\":\"schema_discovery\"") >= 0);
    t.check(find(out, "\"discovery_counts\":{\"total\":6,\"emitted\":3,\"withheld\":3}") >= 0);
}
fn variant_row_units_and_nullable_identity(t: Test&) { t.check(variant_plan_checks()); }

fn lexical_schema_not_live_claim(t: Test&) {
    let raw = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":10,\"title\":\"Template:Inventory\",\"revisions\":[{\"revid\":2,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{#cargo_declare:_table=inventory|key=String|label=String}}\"}}}]}]}}";
    var c = maintainer::Corpus {}; t.equal(c.corpus_add(maintainer::corpus_site, raw), maintainer::CorpusResult.Added);
    var f = profiling::Facts {}; var evidence = str("");
    f.note("Page", "Template:Inventory", "revision", "2");
    format(evidence, f.rows[..f.rows.len - 1], "\tTemplate:Inventory\t2\t0\tdirect\n");
    t.check(maintainer::extract_wiki_page(f, evidence, "Template:Inventory", 10, 2, "wikitext", "{{#cargo_declare:_table=inventory|key=String|label=String}}"));
    let intent = "{\"tables\":[{\"table\":\"inventory\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.key\",\"as\":\"key\"}],\"row_key\":[\"key\"]}";
    var out = str(""); t.check(maintainer::plan_cargo_query(c, intent, f.rows, evidence, out));
    t.check(find(out, "revision_bound_declaration_claim") >= 0);
    t.check(find(out, "\"live_schema_verified\":false") >= 0);
    t.check(find(out, "\"sample_key_checked\":false") >= 0);
    t.check(find(out, "\"fields\":\"i.key=key\"") >= 0);
    let unknown = "{\"tables\":[{\"table\":\"inventory\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.nonexistent\",\"as\":\"key\"}]}";
    out.clear(); t.check(maintainer::plan_cargo_query(c, unknown, f.rows, evidence, out)); t.check(find(out, "\"request\":null") >= 0);
}

fn projected_numeric_join_and_canonical_system_keys(t: Test&) {
    var c = maintainer::Corpus {}; var out = str("");
    let intent = "{\"tables\":[{\"table\":\"a\",\"alias\":\"a\"},{\"table\":\"b\",\"alias\":\"b\"}],\"select\":[{\"field\":\"a._pageID\",\"as\":\"pid\"},{\"field\":\"b.id\",\"as\":\"id\"}],\"joins\":[{\"left\":\"a._pageID\",\"right\":\"b._pageID\"}],\"row_key\":[\"pid\",\"id\"]}";
    let query = "{\"action\":\"cargoquery\",\"tables\":\"a,b\",\"fields\":\"a._pageID=pid,b._pageID=right,b.id=id\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let contradictory = "{\"cargoquery\":[{\"title\":{\"pid\":11,\"right\":\"12\",\"id\":\"Q\"}}]}";
    t.check(!(query_observed(c, intent, query, contradictory, out))); t.equal(out.len, 0);
    let good = "{\"cargoquery\":[{\"title\":{\"pid\":11,\"right\":\"11\",\"id\":\"Q\"}}]}";
    t.check(query_observed(c, intent, query, good, out)); t.check(find(out, "\"sample_key_checked\":true") >= 0);
    let unknown_query = "{\"action\":\"cargoquery\",\"tables\":\"a,b\",\"fields\":\"a._pageID=pid,b.id=id\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let unknown_rows = "{\"cargoquery\":[{\"title\":{\"pid\":11,\"id\":\"Q\"}}]}"; out.clear();
    t.check(query_observed(c, intent, unknown_query, unknown_rows, out));
    t.check(find(out, "\"raw_numeric_unobservable_rows\":1") >= 0);
    t.check(find(out, "\"sample_key_checked\":false") >= 0);
    let sys_intent = "{\"tables\":[{\"table\":\"a\",\"alias\":\"a\"}],\"select\":[{\"field\":\"a._pageID\",\"as\":\"pid\"}],\"row_key\":[\"pid\"]}";
    let sys_query = "{\"action\":\"cargoquery\",\"tables\":\"a\",\"fields\":\"a._pageID=pid\",\"limit\":5}";
    let bad_id = "{\"cargoquery\":[{\"title\":{\"pid\":\"01\"}},{\"title\":{\"pid\":\"1\"}}]}"; out.clear();
    t.check(!(query_observed(c, sys_intent, sys_query, bad_id, out))); t.equal(out.len, 0);
    let same_id = "{\"cargoquery\":[{\"title\":{\"pid\":1}},{\"title\":{\"pid\":\"1\"}}]}";
    t.check(query_observed(c, sys_intent, sys_query, same_id, out));
    t.check(find(out, "\"distinct_keys\":1,\"duplicate_key_rows\":1") >= 0);
    t.check(find(out, "\"sample_key_checked\":false") >= 0);
}
