import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

const revision = "1a72b08b75823aae3110523a81f164a99511e7e7";
fn tree(fields: u8[:] = "", overrides: u8[:] = "{}", classes: u8[:] = "[{\"ascendancies\":[]}]") -> u8[>..] {
    return str("{\"tree\":\"Default\",\"classes\":", classes, ",\"nodes\":{\"root\":{\"out\":[\"1\"],\"in\":[]},\"1\":{\"skill\":1,\"in\":[],\"out\":[\"2\",\"2\"]", fields, "}},\"skillOverrides\":", overrides, "}");
}
fn test_tree_exact(t: Test&) {
    let prop = "{\"type\":5,\"name\":\"Attack Damage\",\"values\":[[\"25%\",0],[null,-1],[\"\",null]],\"displayMode\":0}";
    let grant = str("{\"name\":\"\",\"typeLine\":\"Display\",\"secDescrText\":\"A [Skill]\\nline\",\"properties\":[", prop, "],\"gemTabs\":[{\"name\":null,\"pages\":[{\"skillName\":\"Child\",\"description\":\"<underline>{text}\",\"stats\":[\"First\\nsecond\",\"Same\",\"Same\"]},{\"stats\":[],\"properties\":[]}]}]}");
    let raw = tree(str(",\"stats\":[\"[Charm|Charms]\\ntext\",\"Same\",\"Same\"],\"unlockConstraint\":{\"nodes\":[2,1,99,2],\"ascendancy\":\"A\"},\"grantedSkill\":", grant, ",\"variantEffects\":[{\"effect\":2,\"stats\":[\"Variant\"],\"grantedSkill\":", grant, "}]"), str("{\"2\":{\"skill\":2,\"stats\":[],\"grantedSkill\":", grant, "}}"), "[{\"ascendancies\":[{\"id\":\"A\",\"overridePairs\":{\"1\":2}}]}]");
    let digest = source::sha256_hex(raw); let c = maintainer::OfficialTreeCapture { revision, digest }; var calls = 0;
    t.truth(maintainer::with_official_tree(c, raw) { sources, rows =>
        calls++;
        t.truth(find(sources, digest) >= 0);
        for piece in [
            "nodes/root/out/0\tTreeNode:root\tout\tTreeNode:1",
            "nodes/1/out/0\tTreeNode:1\tout\t=2\twrong_reference_map\tunresolved",
            "nodes/1/out/1\tTreeNode:1\tout\t=2\twrong_reference_map\tunresolved",
            "nodes/1/unlockConstraint/nodes/0\tTreeNode:1\tunlockConstraint.nodes\tTreeSkillOverride:2",
            "nodes/1/unlockConstraint/nodes/2\tTreeNode:1\tunlockConstraint.nodes\t=99\tunresolved_numeric_id",
            "nodes/1/unlockConstraint/ascendancy\tTreeNode:1\tunlockConstraint.ascendancy\tTreeAscendancy:A",
            "nodes/1/stats/0\tTreeNode:1\tstats\t=\"[Charm|Charms]\\ntext\"",
            "nodes/1/stats/2\tTreeNode:1\tstats\t=\"Same\"",
            "skillOverrides/2/stats\tTreeSkillOverride:2\tstats\t=[]\tempty_array",
            "nodes/1/variantEffects/0/stats/0\tTreeNode:1\tvariantEffects.stats\t=\"Variant\"",
            "classes/0/ascendancies/0/overridePairs/1\tTreeAscendancy:A\toverridePairs.source\tTreeNode:1",
            "nodes/1/grantedSkill/gemTabs/0/pages/0/stats/2\tTreeNode:1\tgrantedSkill.gemTabs.pages.stats\t=\"Same\"",
            "nodes/1/grantedSkill/gemTabs/0/pages/1/properties\tTreeNode:1\tgrantedSkill.gemTabs.pages.properties\t=[]",
            "nodes/1/grantedSkill/gemTabs/0/name\tTreeNode:1\tgrantedSkill.gemTabs.name\t=null\tnull_text\tunresolved",
            "nodes/1/variantEffects/0/grantedSkill/gemTabs/0/pages/0/description\tTreeNode:1\tvariantEffects.grantedSkill.gemTabs.pages.description\t=\"<underline>{text}\"",
        ] { t.truth(find(rows, piece) >= 0); }
        for path, i in ["nodes/1/grantedSkill", "nodes/1/variantEffects/0/grantedSkill", "skillOverrides/2/grantedSkill"] {
            let entity = if i == 2 { "TreeSkillOverride:2" } else { "TreeNode:1" }; let rel = if i == 1 { "variantEffects.grantedSkill" } else { "grantedSkill" };
            t.truth(find(rows, str(path, "/properties/0\t", entity, "\t", rel, ".properties\t=", prop, "\tjson_display_property\traw")) >= 0);
        }
        t.truth(find(rows, "\tprerequisite\t") < 0); t.truth(find(rows, "\tgrants skill\t") < 0);
    });
    t.equal(calls, 1);
    let wrong = maintainer::OfficialTreeCapture { revision, "0000000000000000000000000000000000000000000000000000000000000000" };
    t.is_false(maintainer::with_official_tree(wrong, raw) { s, r => calls++; }); t.equal(calls, 1);
}
fn test_tree_reject(t: Test&) {
    var calls = 0;
    fn reject(raw: u8[:]) {
        let digest = source::sha256_hex(raw); let c = maintainer::OfficialTreeCapture { revision, digest };
        t.is_false(maintainer::with_official_tree(c, raw) { s, r => calls++; });
    }
    reject("not json"); reject(str(tree(), "{}"));
    for field in [",\"stats\":null", ",\"stats\":[1]", ",\"stats\":[null]", ",\"sta\\u0074s\":[],\"stats\":[]", ",\"isFree\":1",
        ",\"unlockConstraint\":{\"nodes\":[\"1\"]}", ",\"variantEffects\":[{\"effect\":\"1\"}]", ",\"grantedSkill\":null",
        ",\"grantedSkill\":{\"gemTabs\":[{\"pages\":[{\"stats\":[1]}]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"name\":\"a\",\"na\\u006de\":\"b\"}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[\"1\",1e0]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[\"1\",true]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"values\":[[\"1\",0,2]]}]}",
        ",\"grantedSkill\":{\"properties\":[{\"unknown\":1}]}"] { reject(tree(field)); }
    reject(tree("", "{\"2\":{\"skill\":2},\"2\":{\"skill\":2}}"));
    reject(tree("", "{\"02\":{\"skill\":2}}"));
    reject(tree("", "{\"2\":{\"skill\":3}}"));
    reject(tree("", "{}", "[{\"ascendancies\":[{\"id\":\"A\"},{\"id\":\"A\"}]}]"));
    t.equal(calls, 0);
}

fn test_streamed_identity_ordinal_and_task(t: Test&) {
    let raw = "{\"tree\":\"Default\",\"classes\":[{\"ascendancies\":[{\"id\":\"A\",\"overridePairs\":{\"1\":1}}]}],\"nodes\":{\"root\":{\"in\":[],\"out\":[\"1\"]},\"1\":{\"skill\":1,\"id\":\"P\\u0031\",\"name\":\"Start\",\"stats\":[\"first\"],\"ascendancyId\":\"A\",\"isAscendancyStart\":true,\"out\":[\"2\"],\"in\":[\"root\"]},\"2\":{\"skill\":2,\"id\":\"P2\",\"name\":\"Notable\",\"stats\":[\"first\"],\"ascendancyId\":\"A\",\"isNotable\":true,\"out\":[],\"in\":[\"1\"]},\"3\":{\"skill\":3,\"id\":\"P3\",\"name\":\"Other\",\"stats\":[\"duplicate\",\"duplicate\"],\"out\":[],\"in\":[]}},\"skillOverrides\":{\"1\":{\"skill\":1,\"id\":\"O1\"}}}";
    let digest = source::sha256_hex(raw); let cap = maintainer::OfficialTreeCapture { revision, digest };
    var x = maintainer::IdentityIndex {}; t.truth(maintainer::identity_official(x, "nodes", "source", cap, raw, "Passive"));
    t.truth(maintainer::identity_official(x, "overrides", "source", cap, raw, "Passive", "skillOverrides"));
    let p = maintainer::identity_lookup(x, "nodes", "Passive:P1"); let o = maintainer::identity_lookup(x, "overrides", "Passive:O1");
    t.equal(p.status, maintainer::IdentityStatus.Unique); t.equal(o.status, maintainer::IdentityStatus.Unique);
    var ids = 0;
    t.truth(maintainer::with_official_tree(cap, raw) { s, rows =>
        for row, i in split(rows, '\n') {
            if i == 0 || row.len == 0 { continue; } let f = split(row, '\t'); if f[3] != "id" || f[6] != "raw" { continue; }
            if f[2] == "TreeNode:1" { t.equal(x.records[p.record].ordinal, i - 1); t.equal(f[4], "=\"P1\""); ids++; }
            if f[2] == "TreeSkillOverride:1" { t.equal(x.records[o.record].ordinal, i - 1); ids++; }
        }
    }); t.equal(ids, 2);
    // Membership may select the same row relation used elsewhere, even
    // when it precedes the root/mark/owner observations. Keep exact input
    // order and reversed raw incoming-edge witnesses.
    let selector = maintainer::DeriveLineageSelector { 0, "TreeNode:", maintainer::LineagePredicate { "stats", "=\"first\"" },
           maintainer::LineagePredicate { "isAscendancyStart", "=true" }, maintainer::LineagePredicate { "isNotable", "=true" }, "in", maintainer::DeriveMode.Directed, true };
    let cols = [maintainer::TaskGraphColumn { "Previous", "predecessor", "literal", "N/A" }];
    var bindings = maintainer::TaskBindings {}; var ix = maintainer::IdentityIndex {};
    t.truth(maintainer::task_bind_official(bindings, ix, "official", "tree", cap, raw, "Passive", selector, "id", cols));
    t.equal(bindings.cells.len, 2); t.equal(bindings.cells[1].key, "Passive:P2");
    t.equal(bindings.cells[1].value, "P1"); t.is_false(bindings.cells[1].held);
    t.truth(find(bindings.cells[1].locator, ";edge=forward:nodes/2/in/0") >= 0);
    t.truth(find(bindings.graph_report, "\"official_boundary_edges\":1") >= 0);
    // Duplicate labels outside the selected graph never poison its cells.
    var other = maintainer::TaskBindings {}; var y = maintainer::IdentityIndex {};
    t.truth(maintainer::task_bind_official(other, y, "official", "tree", cap, raw, "Passive", selector, "stats", cols));
    t.equal(other.cells[1].value, "first");
    // A second raw label on a selected vertex remains a held/failed task.
    let token = "\"stats\":[\"first\"]"; let at = find(raw, token); t.truth(at >= 0); let bad = str(raw[..at], "\"stats\":[\"first\",\"first\"]", raw[at + token.len..]);
    let bad_sha = source::sha256_hex(bad); let bad_cap = maintainer::OfficialTreeCapture { revision, bad_sha };
    var rejected = maintainer::TaskBindings {}; var z = maintainer::IdentityIndex {};
    t.is_false(maintainer::task_bind_official(rejected, z, "official", "tree", bad_cap, bad, "Passive", selector, "stats", cols));
    t.equal(rejected.cells.len, 0); t.equal(rejected.graph_report.len, 0);
}
fn test_streamed_late_failure(t: Test&) {
    // Invalid overridePairs is only discovered after all node projections.
    let raw = "{\"tree\":\"Default\",\"classes\":[{\"ascendancies\":[{\"id\":\"A\",\"overridePairs\":[1]}]}],\"nodes\":{\"root\":{\"in\":[],\"out\":[\"1\"]},\"1\":{\"skill\":1,\"id\":\"P1\",\"name\":\"Start\",\"ascendancyId\":\"A\",\"isAscendancyStart\":true,\"out\":[\"2\"],\"in\":[\"root\"]},\"2\":{\"skill\":2,\"id\":\"P2\",\"name\":\"Notable\",\"ascendancyId\":\"A\",\"isNotable\":true,\"out\":[],\"in\":[\"1\"]}},\"skillOverrides\":{}}";
    let digest = source::sha256_hex(raw); let cap = maintainer::OfficialTreeCapture { revision, digest };
    var visits = 0; var manifest = str("sentinel");
    t.is_false(maintainer::visit_official_tree(cap, raw, manifest) { r => visits++; true }); t.truth(visits > 10); t.equal(manifest, "sentinel");
    var calls = 0; t.is_false(maintainer::with_official_tree(cap, raw) { s, r => calls++; }); t.equal(calls, 0);
    var ix = maintainer::IdentityIndex {}; t.is_false(maintainer::identity_official(ix, "nodes", "source", cap, raw, "Passive"));
    t.equal(maintainer::identity_lookup(ix, "nodes", "Passive:P1").status, maintainer::IdentityStatus.Invalid);
    let select = maintainer::DeriveLineageSelector { 0, "TreeNode:", maintainer::LineagePredicate { "ascendancyId", "TreeAscendancy:A" },
           maintainer::LineagePredicate { "isAscendancyStart", "=true" }, maintainer::LineagePredicate { "isNotable", "=true" }, "out", .. };
    var b = maintainer::TaskBindings {}; var x = maintainer::IdentityIndex {};
    t.is_false(maintainer::task_bind_official(b, x, "official", "source", cap, raw, "Passive", select, "name", [maintainer::TaskGraphColumn { "Previous", "predecessor", "literal", "N/A" }]));
    t.equal(b.cells.len, 0); t.equal(b.graph_report.len, 0); t.equal(b.arena.len, 0);
    t.equal(maintainer::identity_lookup(x, "official", "Passive:P1").status, maintainer::IdentityStatus.Invalid);
}
