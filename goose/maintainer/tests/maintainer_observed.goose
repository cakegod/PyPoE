import observed from "..";
import source from "../../source";
import profiling from "../../profiling";
import game from "../../game";
import storage from "../../storage";
import formats from "../../formats";
import testing from "../../../tools/vendor/goose-test/testing";
import std;

let base_start = "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6214,\"revid\":150406";
let base_end = "}}";
let page_facts = "Page:Fireball\trevision\t=150406\nPage:Fireball\ttranscludes\tPage:Template:Item\nPage:Fireball\ttranscludes\tPage:Template:Unlisted\nPage:Fireball\tlinks\tPage:Skill gem\nPage:Fireball\tlinks\tPage:Category:Fire skills\nPage:Fireball\tlinks\tPage:Unlisted link\nPage:Fireball\tloads_module\tResourceLoader:ext.example\n";
let page_evidence = "Page:Fireball\trevision\t=150406\tFireball\t150406\t0\tdirect\nPage:Fireball\ttranscludes\tPage:Template:Item\tFireball\t150406\t3\tdirect\nPage:Fireball\ttranscludes\tPage:Template:Unlisted\tFireball\t150406\t4\tdirect\nPage:Fireball\tlinks\tPage:Skill gem\tFireball\t150406\t5\tdirect\nPage:Fireball\tlinks\tPage:Category:Fire skills\tFireball\t150406\t6\tcandidate\nPage:Fireball\tlinks\tPage:Unlisted link\tFireball\t150406\t7\tcandidate\nPage:Fireball\tloads_module\tResourceLoader:ext.example\tFireball\t150406\t8\tcandidate\n";

fn capture_for(digest: u8[:]) -> maintainer::ParseCapture {
    return maintainer::ParseCapture { "Fireball", 0, 6214, 150406, "2026-12-24T06:49:00Z", digest, "https://www.poe2wiki.net" };
}
fn compare_fixture(raw: u8[:], facts: u8[:], evidence: u8[:], observed_rows: u8[>..]&, coverage: u8[>..]&, comparison: u8[>..]&) -> bool {
    let digest = source::sha256_hex(raw);
    let capture = capture_for(digest);
    return maintainer::compare_observed(raw, capture, facts, evidence, observed_rows, coverage, comparison, source::sha256_hex);
}
fn test_observed_complete_response(t: Test&) {
    let raw = str(base_start,
        ",\"templates\":[{\"ns\":10,\"title\":\"Template:Item\",\"exists\":true},{\"ns\":10,\"title\":\"Template:Item\",\"exists\":true},{\"ns\":828,\"title\":\"Module:Item\",\"exists\":true}],",
        "\"links\":[{\"ns\":0,\"title\":\"Skill gem\",\"exists\":true},{\"ns\":0,\"title\":\"Red link\",\"exists\":false},{\"ns\":-1,\"title\":\"Special:RecentChanges\"}],",
        "\"categories\":[{\"category\":\"Fire_skills\",\"sortkey\":\"ignored\"}],",
        "\"modules\":[\"ext.example\",\"ext.scribunto.logs\"],\"modulescripts\":[\"ext.example\"],\"modulestyles\":[]",
        base_end);
    var obs: u8[>..] = []; var cov: u8[>..] = []; var cmp: u8[>..] = [];
    t.truth(compare_fixture(raw, page_facts, page_evidence, obs, cov, cmp));
    t.truth(starts_with(obs, maintainer::observed_header));
    t.truth(starts_with(cov, maintainer::observed_coverage_header));
    t.truth(starts_with(cmp, maintainer::observed_comparison_header));
    t.truth(find(obs, "\ttemplates\tPage:Template:Item\texists\t2\n") >= 0);
    t.truth(find(obs, "\tlinks\tPage:Red link\tmissing\t1\n") >= 0);
    t.truth(find(obs, "\tcategories\tPage:Category:Fire skills\tunknown\t1\n") >= 0);
    t.truth(find(obs, "\tlinks\tPage:Special:RecentChanges\tunknown\t1\n") >= 0);
    t.truth(find(obs, "\tmodules\tResourceLoader:ext.scribunto.logs\tnot_applicable\t1\n") >= 0);
    t.truth(find(cov, "\ttemplates\tprovided\t3\t2\tno_reported_warning\t") >= 0);
    t.truth(find(cov, "\tmodulestyles\tprovided\t0\t0\t") >= 0);
    t.truth(find(cmp, "\ttransclusion\tPage:Template:Item\tboth\t1\t0\t2\ttemplates\tprovided\tlexical_only\t") >= 0);
    t.truth(find(cmp, "\ttransclusion\tPage:Module:Item\tobserved_only\t0\t0\t1\ttemplates\tprovided\t") >= 0);
    t.truth(find(cmp, "\ttransclusion\tPage:Template:Unlisted\tstatic_only\t1\t0\t0\t\tprovided\t") >= 0);
    t.truth(find(cmp, "\tresource_loader\tResourceLoader:ext.example\tboth\t0\t1\t2\tmodules,modulescripts\tprovided\t") >= 0);
    t.truth(find(cmp, "\tlink_or_category\tPage:Category:Fire skills\tboth\t0\t1\t1\tcategories\tprovided\t") >= 0);
    t.truth(find(cmp, "captured_parse_page_revision_only_transcluded_versions_unknown") >= 0);
    t.truth(find(obs, source::sha256_hex(raw)) >= 0);
}
fn test_partial_and_warnings(t: Test&) {
    let warning = "{\"warnings\":{\"parse\":{\"warnings\":\"untrusted\\n<script>alert(1)</script>\"}},";
    let raw = str(warning, base_start[1..], ",\"templates\":[{\"ns\":828,\"title\":\"Module:Indirect\",\"exists\":true}]", base_end);
    var obs: u8[>..] = []; var cov: u8[>..] = []; var cmp: u8[>..] = [];
    t.truth(compare_fixture(raw, page_facts, page_evidence, obs, cov, cmp));
    t.truth(find(cov, "\ttemplates\tprovided_positive_only\t1\t1\twarned\t") >= 0);
    t.truth(find(cov, "\tlinks\tmissing\t0\t0\twarned\t") >= 0);
    t.truth(find(cmp, "\tPage:Template:Unlisted\tstatic_unconfirmed\t") >= 0);
    t.truth(find(cmp, "\tPage:Module:Indirect\tobserved_only\t") >= 0);
    t.truth(find(cmp, "\tstatic_only\t") < 0);
    t.truth(find(cov, "<script>") < 0);
    obs.clear(); cov.clear(); cmp.clear();
    let continued = str("{\"continue\":{\"x\":\"a\"},", base_start[1..], ",\"templates\":[]", base_end);
    t.truth(compare_fixture(continued, page_facts, page_evidence, obs, cov, cmp));
    t.truth(find(cov, "\ttemplates\tprovided_positive_only\t0\t0\tcontinued\t") >= 0);
    t.truth(find(cmp, "\tstatic_only\t") < 0);
    obs.clear(); cov.clear(); cmp.clear();
    let partial = str(base_start, ",\"templates\":[]", base_end);
    t.truth(compare_fixture(partial, page_facts, page_evidence, obs, cov, cmp));
    t.truth(find(cmp, "\tPage:Template:Unlisted\tstatic_only\t") >= 0);
    t.truth(find(cmp, "\tPage:Unlisted link\tstatic_unconfirmed\t") >= 0);
    t.truth(find(cmp, "\tResourceLoader:ext.example\tstatic_unconfirmed\t") >= 0);
}
fn test_observation_only_and_empty_properties(t: Test&) {
    let raw = str(base_start, ",\"links\":[{\"ns\":10,\"title\":\"Template:Odd\"}],\"modules\":[\"ext.gadget.X\"]", base_end);
    var obs: u8[>..] = []; var cov: u8[>..] = []; var cmp: u8[>..] = [];
    t.truth(compare_fixture(raw, "", "", obs, cov, cmp));
    t.truth(find(cmp, "\tPage:Template:Odd\tstatic_unavailable\t") >= 0);
    t.truth(find(cmp, "\tResourceLoader:ext.gadget.X\tstatic_unavailable\t") >= 0);
    t.truth(find(cmp, "\tobserved_only\t") < 0);
    let empty = str(base_start, base_end);
    obs.clear(); cov.clear(); cmp.clear();
    t.truth(compare_fixture(empty, "", "", obs, cov, cmp));
    t.equal(obs[..], maintainer::observed_header);
    t.equal(cmp[..], maintainer::observed_comparison_header);
    t.equal(split(trim(cov), '\n').len, 7);
}
fn reject<T>(t: T&, raw: u8[:], facts: u8[:] = "", evidence: u8[:] = "") {
    var obs = str("untouched"); var cov = str("untouched"); var cmp = str("untouched");
    t.is_false(compare_fixture(raw, facts, evidence, obs, cov, cmp), raw);
    t.equal(obs[..], "untouched"); t.equal(cov[..], "untouched"); t.equal(cmp[..], "untouched");
}
fn test_malformed_identity_and_lists(t: Test&) {
    for raw in ["{}", "{\"parse\":{}}", "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6214,\"revid\":150407}}",
        "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6215,\"revid\":150406}}",
        "{\"parse\":{\"title\":\"Fake\",\"pageid\":6214,\"revid\":150406}}",
        "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6214.0,\"revid\":150406}}",
        "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6214,\"revid\":150406,\"revid\":150406}}",
        "{\"parse\":{\"title\":\"Fireball\",\"pageid\":6214,\"revid\":150406},\"parse\":{}}"] { reject(t, raw); }
    reject(t, str(base_start, base_end, "junk"));
    reject(t, str("{\"warnings\":null,", base_start[1..], base_end));
    reject(t, str("{\"continue\":1,", base_start[1..], base_end));
    reject(t, str("{\"error\":{\"code\":\"bad\"},", base_start[1..], base_end));
    for suffix in [",\"ns\":10", ",\"links\":null", ",\"links\":{}",
        ",\"links\":[{\"ns\":99999,\"title\":\"Unknown:Thing\"}]", ",\"templates\":[{\"ns\":0,\"title\":\"Template:Wrong\"}]",
        ",\"templates\":[{\"ns\":10,\"title\":\"Template:A\",\"exists\":\"true\"}]",
        ",\"templates\":[{\"ns\":10,\"title\":\"Template:A\",\"exists\":true},{\"ns\":10,\"title\":\"Template:A\",\"exists\":false}]",
        ",\"modules\":[\"Module:Lua\"]", ",\"modulescripts\":[1]", ",\"modulestyles\":[\"bad\\tmodule\"]",
        ",\"links\":[{\"ns\":0,\"title\":\"inject\\nLine\"}]", ",\"links\":[{\"ns\":0,\"title\":\"<script>bad</script>\"}]",
        ",\"links\":[{\"ns\":0,\"title\":\"Fake\",\"title\":\"Other\"}]", ",\"categories\":[{\"sortkey\":\"\"}]",
        ",\"categories\":[{\"category\":\"Bad\\tvalue\"}]"] {
        reject(t, str(base_start, suffix, base_end));
    }
}
fn test_mixed_static_revisions(t: Test&) {
    let raw = str(base_start, base_end);
    reject(t, raw, page_facts, "");
    reject(t, raw, "", page_evidence);
    reject(t, raw, page_facts, str(page_evidence, "Page:Fireball\tlinks\tPage:Wrong\tFireball\t99\t2\tdirect\n"));
    reject(t, raw, str(page_facts, "Page:Fireball\trevision\t=4\n"), page_evidence);
    reject(t, raw, page_facts, str(page_evidence, "Page:Fireball\tlinks\tPage:Wrong\tFireball\t150406\t3\tdirect\n"));
    reject(t, raw, page_facts, "Page:Fireball\trevision\t=150406\tFireball\t150406\t0\tdirect\n");
    reject(t, raw, page_facts, str(page_evidence, "Page:Fireball\trevision\t=150406\tFireball\t150406\t0\tdirect\n"));
}
fn test_capture_guards(t: Test&) {
    let raw = str(base_start, base_end);
    let hash = source::sha256_hex(raw);
    var obs = str("untouched"); var cov = str("untouched"); var cmp = str("untouched");
    for date in ["bad", "2026-02-29T00:00:00Z", "2026-12-24T24:00:00Z", "2026-12-24T00:00:00+00:00"] {
        let c = maintainer::ParseCapture { "Fireball", 0, 6214, 150406, date, hash, "https://www.poe2wiki.net" };
        t.is_false(maintainer::compare_observed(raw, c, "", "", obs, cov, cmp, source::sha256_hex));
    }
    let different = str(raw, " ");
    let c = capture_for(hash);
    t.is_false(maintainer::compare_observed(different, c, "", "", obs, cov, cmp, source::sha256_hex));
    let wrong = maintainer::ParseCapture { "Fireball", 0, 6214, 150406, c.captured_at, hash, "https://unverified.invalid" };
    t.is_false(maintainer::compare_observed(raw, wrong, "", "", obs, cov, cmp, source::sha256_hex));
    t.equal(obs[..], "untouched"); t.equal(cov[..], "untouched"); t.equal(cmp[..], "untouched");
}

fn test_observed_nested_warnings_and_visibility(t: Test&) {
    for name in ["parsewarnings", "parsewarningshtml"] {
        let raw = str(base_start, ",\"", name, "\":[\"warning\"],\"templates\":[]", base_end);
        var obs = str(""); var cov = str(""); var cmp = str("");
        t.truth(compare_fixture(raw, page_facts, page_evidence, obs, cov, cmp));
        t.truth(find(cmp, "\tPage:Template:Unlisted\tstatic_unconfirmed\t") >= 0);
        obs.clear(); cov.clear(); cmp.clear();
        let empty = str(base_start, ",\"", name, "\":[],\"templates\":[]", base_end);
        t.truth(compare_fixture(empty, page_facts, page_evidence, obs, cov, cmp));
        t.truth(find(cmp, "\tPage:Template:Unlisted\tstatic_only\t") >= 0);
    }
    for key in ["missing", "invalid", "suppressed", "titlehidden", "revidhidden", "actionhidden", "loghidden", "texthidden", "contenthidden"] {
        for value in ["true", "false"] {
            let raw = str(base_start, ",\"", key, "\":", value, base_end);
            var obs = str("untouched"); var cov = str(""); var cmp = str("");
            t.is_false(compare_fixture(raw, "", "", obs, cov, cmp));
            t.equal(obs[..], "untouched");
        }
    }
}
