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

let item_intent = "{\"tables\":[{\"table\":\"items\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.metadata_id\",\"as\":\"id\"},{\"field\":\"i.name\",\"as\":\"name\"}],\"filters\":[{\"field\":\"i.class_id\",\"op\":\"eq\",\"value\":\"Bow\"}],\"row_key\":[\"id\"],\"limit\":50}";
let item_request = "{\"action\":\"cargoquery\",\"tables\":\"items\",\"fields\":\"items.metadata_id=id,items.name=name,items.class_id=cls\",\"where\":\"items.class_id='Bow'\",\"limit\":2}";
let item_response = "{\"cargoquery\":[{\"title\":{\"id\":\"Metadata/Items/A\",\"name\":\"Bow A\",\"cls\":\"Bow\"}},{\"title\":{\"id\":\"Metadata/Items/B\",\"name\":\"Bow B\",\"cls\":\"Bow\"}}]}";
fn query_observed(c: maintainer::Corpus&, intent: u8[:], request: u8[:], response: u8[:], out: u8[>..]&) -> bool {
    let r = source::sha256_hex(request); let s = source::sha256_hex(response);
    let cap = maintainer::CargoCapture { maintainer::corpus_site, "2026-01-01T00:00:00Z", r, s };
    let present: maintainer::CargoCapture? = cap;
    return maintainer::plan_cargo_query(c, intent, "", "", out, present, request, response);
}
fn test_item_query_and_literal_safety(t: Test&) {
    var c = maintainer::Corpus {}; var out = str("");
    t.truth(query_observed(c, item_intent, item_request, item_response, out));
    t.truth(find(out, "\"status\":\"validation_request_sample_key_checked\"") >= 0);
    t.truth(find(out, "\"where\":\"i.class_id='Bow'\"") >= 0);
    t.truth(find(out, "\"order_by\":\"i.metadata_id ASC\"") >= 0);
    t.truth(find(out, "\"rows\":") < 0); // plan is not a row export
    let bad = "{\"tables\":[{\"table\":\"items\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.metadata_id\",\"as\":\"id\"}],\"filters\":[{\"field\":\"i.metadata_id\",\"op\":\"eq\",\"value\":\"x' OR 1=1 --\"}]}";
    out.clear();
    t.is_false(query_observed(c, bad, item_request, item_response, out)); t.equal(out.len, 0);
    let duplicate = "{\"cargoquery\":[{\"title\":{\"id\":\"A\",\"name\":\"A\",\"cls\":\"Bow\"}},{\"title\":{\"id\":\"A\",\"name\":\"B\",\"cls\":\"Bow\"}}]}";
    t.truth(query_observed(c, item_intent, item_request, duplicate, out));
    t.truth(find(out, "\"status\":\"duplicate_observed_key\"") >= 0);
    t.truth(find(out, "\"sample_key_checked\":false") >= 0);
    let empty = "{\"cargoquery\":[]}"; out.clear(); t.truth(query_observed(c, item_intent, item_request, empty, out));
    t.truth(find(out, "\"request\":null") >= 0);
}
fn test_quest_join_observation_and_discovery(t: Test&) {
    let intent = "{\"tables\":[{\"table\":\"quests\",\"alias\":\"q\"},{\"table\":\"rewards\",\"alias\":\"r\"}],\"select\":[{\"field\":\"q.id\",\"as\":\"quest\"},{\"field\":\"r.reward_id\",\"as\":\"reward\"}],\"joins\":[{\"left\":\"q._pageID\",\"right\":\"r._pageID\"}],\"row_key\":[\"quest\",\"reward\"]}";
    let query = "{\"action\":\"cargoquery\",\"tables\":\"quests=a,rewards=b\",\"fields\":\"a.id=q,b.reward_id=r,a._pageID=left_pid,b._pageID=right_pid\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let response = "{\"cargoquery\":[{\"title\":{\"q\":\"Q1\",\"r\":\"R1\",\"left_pid\":11,\"right_pid\":\"11\"}},{\"title\":{\"q\":\"Q1\",\"r\":\"R2\",\"left_pid\":12,\"right_pid\":12}}]}";
    var c = maintainer::Corpus {}; var out = str("");
    t.truth(query_observed(c, intent, query, response, out));
    t.truth(find(out, "\"status\":\"paired_join_in_captured_request\"") >= 0);
    t.truth(find(out, "\"join_on\":\"q._pageID=r._pageID\"") >= 0);
    t.truth(find(out, "\"sample_key_checked\":true") >= 0);
    t.truth(find(out, "\"raw_numeric_matching_rows\":2,\"raw_numeric_unobservable_rows\":0") >= 0);
    let mismatched = "{\"action\":\"cargoquery\",\"tables\":\"quests=a,rewards=b\",\"fields\":\"a.id=q,b.reward_id=r,a._pageID=left_pid,b._pageID=right_pid\",\"join_on\":\"a.id=b.quest_id\",\"limit\":5}";
    out.clear(); t.truth(query_observed(c, intent, mismatched, response, out));
    t.truth(find(out, "\"status\":\"unverified_join_pair\"") >= 0);
    t.truth(find(out, "\"request\":null") >= 0);
    out.clear(); t.truth(query_observed(c, "{\"tables\":[],\"discover_limit\":3}", query, response, out));
    t.truth(find(out, "\"status\":\"schema_discovery\"") >= 0);
    t.truth(find(out, "\"discovery_counts\":{\"total\":6,\"emitted\":3,\"withheld\":3}") >= 0);
}

// Code-derived synthetic of the user's Module:Item path, independently
// frozen: filtered page IDs [102,102,103], skill IDs [A,B,C]; page count 2.
// Namespace, unrelated base and non-null metadata controls must be excluded.
struct VariantRow { pageid: i64, metadata: const u8[:], base: const u8[:], ns: i64, skill: const u8[:] }
const variants = [
    VariantRow { 102, "", "Base-A", 0, "A" }, VariantRow { 102, "", "Base-A", 0, "B" },
    VariantRow { 103, "", "Base-A", 0, "C" }, VariantRow { 104, "", "Base-A", 2, "Z" },
    VariantRow { 105, "", "Base-B", 0, "D" }, VariantRow { 106, "Standalone", "Base-A", 0, "E" },
];
fn synthetic_variant_response(filtered: bool) -> u8[>..] {
    var out = str("{\"cargoquery\":["); var count = 0;
    for row in variants {
        if filtered && !(row.metadata == "" && row.base == "Base-A" && row.ns == 0) { continue; }
        if count > 0 { out.push(','); } count++;
        format(out, "{\"title\":{\"pid\":", row.pageid, ",\"metadata\":");
        if row.metadata == "" { out.append("null"); } else { json::format_string(out, row.metadata); }
        out.append(",\"base\":"); json::format_string(out, row.base);
        format(out, ",\"ns\":", row.ns, ",\"gem_pid\":", row.pageid, ",\"skill_pid\":", row.pageid, ",\"skill\":"); json::format_string(out, row.skill); out.append("}}");
    }
    out.append("]}"); return out;
}
fn synthetic_variant_intent(renamed: bool, key_json: u8[:]) -> u8[>..] {
    let a = if renamed { "catalogue" } else { "items" }; let g = if renamed { "links" } else { "skill_gems" }; let s = if renamed { "effects" } else { "skill" };
    let metadata = if renamed { "meta" } else { "metadata_id" }; let base = if renamed { "parent" } else { "base_item_id" };
    let ns = if renamed { "namespace" } else { "_pageNamespace" }; let skill = if renamed { "sid" } else { "id" };
    return str("{\"tables\":[{\"table\":\"", a, "\",\"alias\":\"i\"},{\"table\":\"", g, "\",\"alias\":\"g\"},{\"table\":\"", s,
        "\",\"alias\":\"s\"}],\"select\":[{\"field\":\"i._pageID\",\"as\":\"pid\"},{\"field\":\"i.", metadata,
        "\",\"as\":\"metadata\"},{\"field\":\"s.", skill, "\",\"as\":\"skill\"}],\"joins\":[{\"left\":\"i._pageID\",\"right\":\"g._pageID\"},{\"left\":\"g._pageID\",\"right\":\"s._pageID\"}],\"filters\":[{\"field\":\"i.",
        metadata, "\",\"op\":\"is_null\"},{\"field\":\"i.", base, "\",\"op\":\"eq\",\"value\":\"Base-A\"},{\"field\":\"i.", ns,
        "\",\"op\":\"eq\",\"value\":0}],\"row_key\":", key_json, ",\"limit\":50}");
}
fn synthetic_variant_request(renamed: bool, filtered: bool) -> u8[>..] {
    let a = if renamed { "catalogue" } else { "items" }; let g = if renamed { "links" } else { "skill_gems" }; let s = if renamed { "effects" } else { "skill" };
    let metadata = if renamed { "meta" } else { "metadata_id" }; let base = if renamed { "parent" } else { "base_item_id" };
    let ns = if renamed { "namespace" } else { "_pageNamespace" }; let skill = if renamed { "sid" } else { "id" };
    var out = str("{\"action\":\"cargoquery\",\"tables\":\"", a, "=i,", g, "=g,", s, "=s\",\"fields\":\"i._pageID=pid,i.", metadata,
          "=metadata,i.", base, "=base,i.", ns, "=ns,s.", skill, "=skill,g._pageID=gem_pid,s._pageID=skill_pid\",\"join_on\":\"i._pageID=g._pageID,g._pageID=s._pageID\",\"limit\":50");
    if filtered { format(out, ",\"where\":\"i.", metadata, " IS NULL AND i.", base, "='Base-A' AND i.", ns, "=0\""); }
    out.push('}'); return out;
}
fn variant_plan_checks() -> bool {
    var c = maintainer::Corpus {};
    let response = synthetic_variant_response(true);
    if find(response, "\"pid\":104") >= 0 || find(response, "\"pid\":105") >= 0 || find(response, "\"pid\":106") >= 0 { return false; }
    for renamed in [false, true] {
        let request = synthetic_variant_request(renamed, true);
        let intent = synthetic_variant_intent(renamed, "[\"pid\",\"skill\"]");
        var out = str("");
        if !query_observed(c, intent, request, response, out) ||
            find(out, "\"returned_rows\":3") < 0 || find(out, "\"distinct_keys\":3,\"duplicate_key_rows\":0,\"missing_key_rows\":0") < 0 ||
            find(out, "\"sample_key_checked\":true") < 0 || find(out, "\"row_unit\":\"raw_joined_rows_no_grouping\"") < 0 ||
            find(out, " IS NULL AND ") < 0 { return false; }
        let page_only = synthetic_variant_intent(renamed, "[\"pid\"]"); var page_plan = str("");
        if !query_observed(c, page_only, request, response, page_plan) ||
            find(page_plan, "\"distinct_keys\":2,\"duplicate_key_rows\":1") < 0 ||
            find(page_plan, "\"status\":\"duplicate_observed_key\"") < 0 || find(page_plan, "\"sample_key_checked\":false") < 0 { return false; }
        let null_key = synthetic_variant_intent(renamed, "[\"metadata\"]"); var null_plan = str("");
        if !query_observed(c, null_key, request, response, null_plan) ||
            find(null_plan, "\"missing_key_rows\":3") < 0 || find(null_plan, "\"status\":\"missing_observed_key\"") < 0 { return false; }
        // Unfiltered population is not silently projected as the intended
        // filtered query. Its observed keys/count remain scoped to that capture.
        let all = synthetic_variant_response(false); let other_request = synthetic_variant_request(renamed, false);
        var other_plan = str("");
        if !query_observed(c, intent, other_request, all, other_plan) || find(other_plan, "\"returned_rows\":6") < 0 ||
            find(other_plan, "\"same_filter_expression\":false") < 0 || find(other_plan, "\"sample_key_checked\":false") < 0 { return false; }
        // A repinned contradictory response with the matching predicate text
        // cannot certify the requested sample merely because IDs are unique.
        var contradiction = str("");
        if !query_observed(c, intent, request, all, contradiction) ||
            find(contradiction, "\"same_filter_expression\":true") < 0 ||
            find(contradiction, "\"matching_rows\":3,\"contradictory_rows\":3,\"unobservable_rows\":0") < 0 ||
            find(contradiction, "\"sample_key_checked\":false") < 0 { return false; }
    }
    return true;
}
fn test_variant_row_units_and_nullable_identity(t: Test&) { t.truth(variant_plan_checks()); }

fn test_lexical_schema_not_live_claim(t: Test&) {
    let raw = "{\"query\":{\"pages\":[{\"pageid\":1,\"ns\":10,\"title\":\"Template:Inventory\",\"revisions\":[{\"revid\":2,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{#cargo_declare:_table=inventory|key=String|label=String}}\"}}}]}]}}";
    var c = maintainer::Corpus {}; t.equal(c.corpus_add(maintainer::corpus_site, raw), maintainer::CorpusResult.Added);
    var f = profiling::Facts {}; var evidence = str("");
    f.note("Page", "Template:Inventory", "revision", "2");
    format(evidence, f.rows[..f.rows.len - 1], "\tTemplate:Inventory\t2\t0\tdirect\n");
    t.truth(maintainer::extract_wiki_page(f, evidence, "Template:Inventory", 10, 2, "wikitext", "{{#cargo_declare:_table=inventory|key=String|label=String}}"));
    let intent = "{\"tables\":[{\"table\":\"inventory\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.key\",\"as\":\"key\"}],\"row_key\":[\"key\"]}";
    var out = str(""); t.truth(maintainer::plan_cargo_query(c, intent, f.rows, evidence, out));
    t.truth(find(out, "revision_bound_declaration_claim") >= 0);
    t.truth(find(out, "\"live_schema_verified\":false") >= 0);
    t.truth(find(out, "\"sample_key_checked\":false") >= 0);
    t.truth(find(out, "\"fields\":\"i.key=key\"") >= 0);
    let unknown = "{\"tables\":[{\"table\":\"inventory\",\"alias\":\"i\"}],\"select\":[{\"field\":\"i.nonexistent\",\"as\":\"key\"}]}";
    out.clear(); t.truth(maintainer::plan_cargo_query(c, unknown, f.rows, evidence, out)); t.truth(find(out, "\"request\":null") >= 0);
}

fn test_projected_numeric_join_and_canonical_system_keys(t: Test&) {
    var c = maintainer::Corpus {}; var out = str("");
    let intent = "{\"tables\":[{\"table\":\"a\",\"alias\":\"a\"},{\"table\":\"b\",\"alias\":\"b\"}],\"select\":[{\"field\":\"a._pageID\",\"as\":\"pid\"},{\"field\":\"b.id\",\"as\":\"id\"}],\"joins\":[{\"left\":\"a._pageID\",\"right\":\"b._pageID\"}],\"row_key\":[\"pid\",\"id\"]}";
    let query = "{\"action\":\"cargoquery\",\"tables\":\"a,b\",\"fields\":\"a._pageID=pid,b._pageID=right,b.id=id\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let contradictory = "{\"cargoquery\":[{\"title\":{\"pid\":11,\"right\":\"12\",\"id\":\"Q\"}}]}";
    t.is_false(query_observed(c, intent, query, contradictory, out)); t.equal(out.len, 0);
    let good = "{\"cargoquery\":[{\"title\":{\"pid\":11,\"right\":\"11\",\"id\":\"Q\"}}]}";
    t.truth(query_observed(c, intent, query, good, out)); t.truth(find(out, "\"sample_key_checked\":true") >= 0);
    let unknown_query = "{\"action\":\"cargoquery\",\"tables\":\"a,b\",\"fields\":\"a._pageID=pid,b.id=id\",\"join_on\":\"a._pageID=b._pageID\",\"limit\":5}";
    let unknown_rows = "{\"cargoquery\":[{\"title\":{\"pid\":11,\"id\":\"Q\"}}]}"; out.clear();
    t.truth(query_observed(c, intent, unknown_query, unknown_rows, out));
    t.truth(find(out, "\"raw_numeric_unobservable_rows\":1") >= 0);
    t.truth(find(out, "\"sample_key_checked\":false") >= 0);
    let sys_intent = "{\"tables\":[{\"table\":\"a\",\"alias\":\"a\"}],\"select\":[{\"field\":\"a._pageID\",\"as\":\"pid\"}],\"row_key\":[\"pid\"]}";
    let sys_query = "{\"action\":\"cargoquery\",\"tables\":\"a\",\"fields\":\"a._pageID=pid\",\"limit\":5}";
    let bad_id = "{\"cargoquery\":[{\"title\":{\"pid\":\"01\"}},{\"title\":{\"pid\":\"1\"}}]}"; out.clear();
    t.is_false(query_observed(c, sys_intent, sys_query, bad_id, out)); t.equal(out.len, 0);
    let same_id = "{\"cargoquery\":[{\"title\":{\"pid\":1}},{\"title\":{\"pid\":\"1\"}}]}";
    t.truth(query_observed(c, sys_intent, sys_query, same_id, out));
    t.truth(find(out, "\"distinct_keys\":1,\"duplicate_key_rows\":1") >= 0);
    t.truth(find(out, "\"sample_key_checked\":false") >= 0);
}
