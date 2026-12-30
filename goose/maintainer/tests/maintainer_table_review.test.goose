import formats from "../../formats";
import maintainer from "..";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;
import .maintainer_table_review_helpers;
fn literal_table_key_order_markup_and_new_row(t: Test&) {
    let source = str("<!--\n{|\n! Fake\n|}\n-->\nIntro café 魔\n", recipe_table); let capture = tr_capture(source); let request = tr_request(capture, "Recipe", "ID", "[]", recipe_candidate); var out = str("");
    t.check(maintainer::review_tables(capture, request, 100, 65536, out));
    t.check(find(out, "\"source_rows\":3") >= 0); t.check(find(out, "\"candidate_rows\":4") >= 0); t.check(find(out, "\"added_keys\":1") >= 0); t.check(find(out, "\"same_row_order\":false") >= 0);
    t.check(find(out, "same_label_different_markup") >= 0); t.check(find(out, "different_authored_value") >= 0); t.check(find(out, "\"different_cells_or_attributes\":2") >= 0); t.check(find(out, "\"key\":\"Recipe:D\",\"status\":\"candidate_only\"") >= 0); t.check(find(out, "<nowiki>A||B</nowiki>") >= 0);
    let no_rules: maintainer::TableRowRule[0] = []; var parsed = maintainer::ReviewTable {}; t.check(maintainer::parse_review_table(source, 1, no_rules, "Recipe", "ID", parsed)); t.equal(parsed.rows.len, 3); t.equal(parsed.headers.len, 3);
    let cell = parsed.cells[1]; t.equal(source[cell.span.start..cell.span.end], "[[Herb|Leaf]]"); t.equal(cell.value, "[[Herb|Leaf]]"); t.equal(parsed.rows[0].key, "Recipe:A");
}
fn generated_offer_contract_preserves_authored_args(t: Test&) {
    let capture = tr_capture(offer_table); let request = tr_request(capture, "Offer", "", offer_rules, offer_candidate); var out = str("");
    t.check(maintainer::review_tables(capture, request, 10, 65536, out)); t.check(find(out, "conditional_source_equivalence") >= 0); t.check(find(out, "\"same_authored_cells\":4") >= 0); t.check(find(out, "\"conditional_projection_cells\":2") >= 0); t.check(find(out, "\"held_rows\":0") >= 0); t.check(find(out, "\"rendered_equivalence\":\"not_executed\"") >= 0); t.check(find(out, "declared_unexecuted") >= 0); t.check(find(out, "Offer:AB7") >= 0);
    // Unknown override changes semantics; cannot reuse a declared rule.
    let bad = "{| class=\"vendor\"\n! Item !! Price !! Notes\n|-\n{{Offer row|offer=AB7|format=row|price=5|override=Surprise}} || Text\n|}"; let p = tr_capture(bad); let q = tr_request(p, "Offer", "", offer_rules, bad); out.clear(); t.check(maintainer::review_tables(p, q, 10, 65536, out)); t.check(find(out, "unknown or ambiguous row template/arguments") >= 0 || find(out, "row does not match declared logical column count") >= 0); t.check(find(out, "\"held_rows\":1") >= 0);
}
fn table_holds_complex_scope_and_duplicate_identity(t: Test&) {
    for input in ["{|\n! ID !! Value\n|-\n| A || rowspan=\"2\" | A\n|}", "{|\n! ID !! Value\n|-\n| A\n| {|\n! Nested\n|}\n|}", "{|\n! ID !! ID\n|-\n| A || B\n|}", "{|\n! ID !! Value\n|-\n| A || 1\n|-\n| A || 2\n|}", "{|\n! ID !! Value\n|-\n{{Unknown row|id=A}}\n|}"] {
        let cap = tr_capture(input); let req = tr_request(cap, "Recipe", "ID", "[]", input); var out = str("");
        t.check(maintainer::review_tables(cap, req, 10, 65536, out)); t.check(find(out, "\"status\":\"held\"") >= 0 || find(out, "\"table_status\":\"held\"") >= 0); t.check(find(out, "\"publish_authorized\":false") >= 0); t.check(find(out, "conditional_source_equivalence") < 0);
    }
}
fn resolver_observation_provenance_and_label_discrepancy(t: Test&) {
    let cap = tr_capture(recipe_table); let req = tr_request(cap, "Recipe", "ID", "[]", recipe_table); let hash = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    let cells = [maintainer::TableResolvedCell { "Recipe:A", "Ingredient", "Leaf", "Cargo:Recipes", hash, "record-A", "row:1", false, true, "literal_link_label" }, maintainer::TableResolvedCell { "Recipe:A", "Ingredient", "Leaf", "Cargo:Recipes", hash, "record-A", "row:1:alternate", false, true, "literal_link_label" },
          maintainer::TableResolvedCell { "Recipe:B", "Ingredient", "Ore", "Cargo:Recipes", hash, "record-B", "row:2", false, true, "literal_link_label" }, maintainer::TableResolvedCell { "Recipe:C", "Amount", "None", "Cargo:Recipes", hash, "record-C", "row:3", false, true, "literal_link_label" },
          maintainer::TableResolvedCell { "Recipe:A", "Amount", "5", "Cargo:Recipes", hash, "record-A", "row:1", false, true }, maintainer::TableResolvedCell { "Recipe:A", "Amount", "7", "Graph:Other", hash, "record-other", "row:4", false, true }];
    var out = str(""); t.check(maintainer::review_tables(cap, req, 10, 65536, out, cells));
    t.check(find(out, "\"candidate_equivalence\":\"authored_value_equivalence\"") >= 0); t.check(find(out, "review_source_discrepancies") >= 0); t.check(find(out, "same_supplied_source_label") >= 0); t.check(find(out, "different_supplied_source_label") >= 0); t.check(find(out, "different_bytes_rendered_value_unresolved") >= 0); t.check(find(out, "\"candidate_count\":2") >= 0); t.check(find(out, "\"locator_count\":2") >= 0); t.check(find(out, "trusted_adapter_source_observation") >= 0); t.check(find(out, "\"resolver_label_different_cells\":1") >= 0); t.check(find(out, "\"resolver_held_cells\":1") >= 0);
    let bad = str(req[..req.len - 1], ",\"resolved\":[{\"key\":\"Recipe:A\",\"column\":\"Ingredient\",\"value\":\"Leaf\",\"artifact\":\"Fake\",\"sha256\":\"", hash, "\",\"record\":\"A\",\"locator\":\"1\",\"observed\":true}]}"); out.clear(); out.append("untouched"); t.check(!(maintainer::review_tables(cap, bad, 10, 65536, out))); t.equal(out[..], "untouched");
}

fn capture_rule_pin_and_historical_scope(t: Test&) {
    let source = "{|\n! ID !! Value\n|-\n| A || 5\n|}";
    var snap = str("{\"query\":{\"pages\":[{\"title\":\"Recipes\",\"ns\":0,\"pageid\":1,\"lastrevid\":18,\"revisions\":[{\"revid\":17,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":"); json::format_string(snap, source); snap.append("}}}]}, {\"title\":\"Template:Row\",\"ns\":10,\"pageid\":2,\"revisions\":[{\"revid\":21,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":\"{{{id}}}\\n{{{value}}}\"}}}]}]}}");
    let proof = "{{{id}}}\n{{{value}}}"; let sha = source::sha256_hex(proof);
    let rule = str("[{\"template\":\"Template:Row\",\"identity_arg\":\"id\",\"outputs\":[{\"column\":\"Value\",\"mode\":\"argument\",\"field\":\"value\"}],\"contract\":{\"page\":\"Template:Row\",\"revision\":21,\"sha256\":\"", sha, "\",\"first_line\":1,\"last_line\":2,\"witnesses\":[\"{{{value}}}\"]}}]");
    let req = tr_request(snap, "Recipe", "ID", rule, source); var out = str("");
    t.check(maintainer::review_tables(snap, req, 10, 65536, out)); t.check(find(out, "captured_lexical_contract_declared_outputs") >= 0); t.check(find(out, "\"snapshot_freshness\":\"historical\"") >= 0); t.check(find(out, "\"captured_latest_revision\":18") >= 0);
    let at = find(req, "{{{value}}}"); let forged = str(req[..at], "{{{other}}}", req[at + 11..]); out.clear(); out.append("untouched"); t.check(!(maintainer::review_tables(snap, forged, 10, 65536, out))); t.equal(out[..], "untouched");
}
