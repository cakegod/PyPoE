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

fn test_qualified_modifier(t: Test&) {
    var g = profiling::Graph {}; g.table(1); g.table(1); g.relation(0, 1, 0); g.add(0, 0, 0);
    g.relation(0, 0, 0); g.add(0, 0, 0);
    var ids = profiling::Identities {}; ids.record("SpellDamage1"); ids.record("spell_damage_+%");
    let specs = [game::TableSpec { "Mods.dat", 0, "Stat1:ref|out Stat1Min:int Stat1Max:int" }, game::TableSpec { "Stats.dat", 0, "Id:ref|string" }];
    let inputs = [knowledge::Input { "Mods.dat", 1, "ok" }, knowledge::Input { "Stats.dat", 1, "ok" }];
    var index = storage::Index {}; var v = knowledge::View { g, ids, specs, inputs, "", index };
    let layout = game::layout(specs[0].description, 4);
    let table = game::open_dat("\x01\0\0\0\0\0\0\0\0\0\0\0\x0e\0\0\0\x12\0\0\0\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb", layout, 4);
    var out = str("["); v.ranges(out, 0, table, false, -1, -1);
    t.contains(out, "\"id\":\"spell_damage_+%\""); t.contains(out, "\"minimum\":14,\"maximum\":18");
    t.contains(out, "\"lowField\":\"Stat1Min\"");
}
