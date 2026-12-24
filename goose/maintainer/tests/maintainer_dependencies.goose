import maintainer from "..";
import profiling from "../../profiling";
import source from "../../source";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import formats from "../../formats";
import std;
import json;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_dependency_literal_frontier(t: Test&) {
    var ix = maintainer::DependencyIndex {}; let pin = source::sha256_hex("source");
    t.truth(maintainer::dependency_page(ix, "Article", 0, 1, 0, 10, "wikitext", "{{Example}} [[Noise]]", pin));
    let q = [maintainer::DependencyQuery { "Page:Article", "code" }]; var out = str("");
    t.truth(maintainer::plan_dependencies(ix, q, 3, 10, 65536, out));
    t.truth(find(out, "\"title\":\"Template:Example\"") >= 0); t.truth(find(out, "\"title\":\"Noise\"") < 0);
}

fn test_dependency_recursive_source_scope_and_id(t: Test&) {
    var ix = maintainer::DependencyIndex {}; let pin = source::sha256_hex("captured");
    fn add(title: u8[:], ns: i64, id: i64, model: u8[:], text: u8[:], latest: i64 = 0) { t.truth(maintainer::dependency_page(ix, title, ns, id, latest, id + 100, model, text, pin)); }
    add("Article", 0, 1, "wikitext", "{{Example}} {{Documentation}} [[Noise]]");
    add("Template:Example", 10, 2, "wikitext", "{{#invoke:Tool|render}} {{Example}}");
    add("Module:Tool", 828, 3, "Scribunto", "local core = require('Module:Core')\nlocal data = mw.loadData('Module:Settings')\nlocal s = require('Module:Tool/sandbox')\nreturn {}\n");
    add("Module:Tool/sandbox", 828, 4, "Scribunto", "return require('Module:ShouldNotFetch')");
    add("Module:Settings", 828, 5, "json", "{\"x\":1}");
    let queries = [maintainer::DependencyQuery { "Page:Article", "code" }, maintainer::DependencyQuery { "PageId:2", "code" }, maintainer::DependencyQuery { "PageId:99", "game" }];
    var out = str(""); t.truth(maintainer::plan_dependencies(ix, queries, 4, 10, 65536, out));
    t.truth(find(out, "\"kind\":\"pageid\",\"pageid\":99") >= 0); t.truth(find(out, "\"title\":\"Module:Core\"") >= 0);
    t.truth(find(out, "\"explicit_scope_required\"") >= 0); t.truth(find(out, "\"captured_opaque_model\"") >= 0);
    t.truth(find(out, "\"title\":\"Module:ShouldNotFetch\"") < 0); t.truth(find(out, "\"title\":\"Noise\"") < 0);
    t.truth(find(out, "\"revision\":103") >= 0); t.truth(find(out, pin) >= 0);
    var short = str(""); t.truth(maintainer::plan_dependencies(ix, queries[..1], 1, 10, 65536, short));
    t.truth(find(short, "\"title\":\"Module:Core\"") < 0);
    var excluded = str(""); t.truth(maintainer::plan_dependencies(ix, queries, 4, 10, 65536, excluded, ["Page:Module:Core", "PageId:99"]));
    t.truth(find(excluded, "\"excluded_by_caller_scope\"") >= 0); t.truth(find(excluded, "\"title\":\"Module:Core\"") < 0); t.truth(find(excluded, "\"kind\":\"pageid\",\"pageid\":99") < 0);
}
fn test_dependency_schema_holds_and_stale_scope(t: Test&) {
    var ix = maintainer::DependencyIndex {}; let pin = source::sha256_hex("schema capture");
    t.truth(maintainer::dependency_page(ix, "Template:Inventory row", 10, 11, 101, 101, "wikitext", "{{#cargo_declare:_table=Inventory|name=String|tier=Integer}}", pin));
    t.truth(maintainer::dependency_page(ix, "Reader", 0, 12, 102, 102, "wikitext", "{{#cargo_query:tables=Inventory|fields=name}} {{#cargo_query:tables=UnknownTable|fields=id}}", pin));
    t.truth(maintainer::dependency_page(ix, "Historical", 0, 13, 104, 103, "wikitext", "{{StaleTarget}}", pin));
    let q = [maintainer::DependencyQuery { "Page:Reader", "cargo" }, maintainer::DependencyQuery { "Page:Historical", "code" }]; var out = str("");
    t.truth(maintainer::plan_dependencies(ix, q, 4, 10, 65536, out));
    t.truth(find(out, "\"title\":\"Template:Inventory row\"") >= 0); t.truth(find(out, "CargoTable:UnknownTable") >= 0);
    t.truth(find(out, "\"typed_observation_needed\"") >= 0); t.truth(find(out, "\"newer_revision_available\"") >= 0);
    t.truth(find(out, "\"title\":\"Template:StaleTarget\"") < 0); t.truth(find(out, "\"title\":\"Template:UnknownTable\"") < 0);
}
fn test_dependency_budget_and_duplicate_source_atomic(t: Test&) {
    var ix = maintainer::DependencyIndex {}; let pin = source::sha256_hex("hub"); var raw = str("");
    for i in 200 { format(raw, "{{T", i, "}}\n"); }
    t.truth(maintainer::dependency_page(ix, "Hub", 0, 1, 1, 1, "wikitext", raw, pin));
    let q = [maintainer::DependencyQuery { "Page:Hub", "code" }]; var out = str("");
    t.truth(maintainer::plan_dependencies(ix, q, 2, 3, 8192, out)); t.truth(out.len <= 8192);
    var nodes: json::Node[>..] = []; var decoded = str(""); let root, error = json::parse(out, nodes, decoded);
    let coverage = json::member(root, "coverage"); let n, ok = json::as_i64(json::member(coverage, "frontier")); t.truth(ok); t.equal(n, 3);
    let omitted, ok2 = json::as_i64(json::member(coverage, "fanout_omitted_observations")); t.truth(ok2); t.truth(omitted > 0);
    let more, ok3 = json::as_i64(json::member(coverage, "frontier_omitted")); t.truth(ok3); t.truth(more > 0);
    var again = str(""); t.truth(maintainer::plan_dependencies(ix, q, 2, 3, 8192, again)); t.equal(out[..], again[..]);
    t.is_false(maintainer::dependency_page(ix, "Hub", 0, 1, 1, 1, "wikitext", raw, pin));
    var keep = str("keep"); t.is_false(maintainer::plan_dependencies(ix, q, 2, 3, 8192, keep)); t.equal(keep[..], "keep");
}

fn test_dependency_pinned_line_scope_and_literal_candidate(t: Test&) {
    var ix = maintainer::DependencyIndex {}; let pin = source::sha256_hex("capture");
    let raw = "{{Header}}\n<includeonly>{{#invoke:Tool|render}}</includeonly>\n{{#invoke:{{{mod}}}|f}}\n{{Footer}}\n";
    let hash = source::sha256_hex(raw);
    t.truth(maintainer::dependency_page(ix, "Template:Table", 10, 10, 100, 100, "wikitext", raw, pin));
    let q = [maintainer::DependencyQuery { "Page:Template:Table", "code", 2, 3, 100, hash }]; var out = str("");
    t.truth(maintainer::plan_dependencies(ix, q, 3, 20, 65536, out));
    t.truth(find(out, "\"title\":\"Module:Tool\"") >= 0); t.truth(find(out, "candidate_literal_not_in_supplied_sources") >= 0);
    t.truth(find(out, "\"claim_confidence\":\"candidate\"") >= 0);
    t.truth(find(out, "\"title\":\"Template:Header\"") < 0); t.truth(find(out, "\"title\":\"Template:Footer\"") < 0);
    t.truth(find(out, "\"title\":\"Module:{{{") < 0); t.truth(find(out, "\"unresolved_dependency\"") >= 0);
    var bad = str("keep"); let wrong = [maintainer::DependencyQuery { "Page:Template:Table", "code", 2, 3, 101, hash }];
    t.is_false(maintainer::plan_dependencies(ix, wrong, 3, 20, 65536, bad)); t.equal(bad[..], "keep");
    let past = [maintainer::DependencyQuery { "Page:Template:Table", "code", 2, 100, 100, hash }];
    t.is_false(maintainer::plan_dependencies(ix, past, 3, 20, 65536, bad)); t.equal(bad[..], "keep");
    let unpinned = [maintainer::DependencyQuery { "Page:Template:Table", "code", 2, 3 }];
    t.is_false(maintainer::plan_dependencies(ix, unpinned, 3, 20, 65536, bad));
}
