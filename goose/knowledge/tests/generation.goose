import formats from "../../formats";
import gems from "../../gems";
import source from "../../source";
import storage from "../../storage";
import knowledge from "..";
import game from "../../game";
import profiling from "../../profiling";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_generation_integrity(t: Test&) {
    var g = profiling::Graph {}; g.table(1); g.table(1); g.relation(0, 1, 0); g.add(0, 0, 3); g.add(0, 0, 4);
    var ids = profiling::Identities {}; ids.record("ItemA"); ids.record("SkillB");
    let specs = [game::TableSpec { "A.dat", 0, "Skills:ref|list|ref|out" }, game::TableSpec { "B.dat", 0, "Id:ref|string" }];
    let inputs = [knowledge::Input { "A.dat", 1, "ok" }, knowledge::Input { "B.dat", 1, "ok" }];
    let bytes = knowledge::pack(g, ids);
    var restored = profiling::Graph {}; var keys = profiling::Identities {};
    t.truth(knowledge::unpack(bytes, restored, keys));
    t.truth(knowledge::consistent(restored, keys, specs, inputs, 2));
    t.equal(restored.edges[..], g.edges[..]); t.equal(keys.identity(1), "SkillB");
    restored.relations[0].column = 2;
    t.truth(!knowledge::consistent(restored, keys, specs, inputs, 2));
    restored.relations[0].column = 0;
    keys.ends[1] = -1;
    t.truth(!knowledge::consistent(restored, keys, specs, inputs, 2));
    for i in bytes.len {
        var bad = profiling::Graph {}; var unused = profiling::Identities {};
        t.truth(!knowledge::unpack(bytes[..i], bad, unused));
    }
}
