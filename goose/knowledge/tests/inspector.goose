import formats from "../../formats";
import gems from "../../gems";
import source from "../../source";
import storage from "../../storage";
import knowledge from "..";
import game from "../../game";
import profiling from "../../profiling";
import std;
import json;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_embedded_evidence(t: Test&) {
    let page = knowledge::html("{\"id\":\"</script><img src=x>\"}");
    t.contains(page, "\\u003c/script>\\u003cimg src=x>");
    t.truth(find(page, "<img src=x>") < 0);
}
fn test_reference_page(t: Test&) {
    var g = profiling::Graph {}; g.table(1); g.table(1); g.relation(0, 1, 0); g.add(0, 0, 3); g.add(0, 0, 4);
    var ids = profiling::Identities {}; ids.record("ItemA"); ids.record("SkillB");
    let specs = [game::TableSpec { "A.dat", 0, "Skills:ref|list|ref|out" }, game::TableSpec { "B.dat", 0, "Id:ref|string" }];
    let inputs = [knowledge::Input { "A.dat", 1, "ok" }, knowledge::Input { "B.dat", 1, "ok" }];
    var index = storage::Index {}; var v = knowledge::View { g, ids, specs, inputs, "", index };
    var out = str(""); v.neighbours(out, 1, true, 1, 1);
    var nodes: json::Node[>..] = []; var text = str(""); let node, error = json::parse(out, nodes, text);
    t.truth(node != null); t.contains(out, "\"total\":2"); t.contains(out, "\"element\":3");
    t.truth(find(out, "\"element\":4") < 0); t.contains(out, "\"id\":\"ItemA\"");
}
