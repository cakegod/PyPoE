import formats from "../../formats";
import gems from "../../gems";
import source from "../../source";
import storage from "../../storage";
import knowledge from "..";
import game from "../../game";
import profiling from "../../profiling";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_typed_rules(t: Test&) {
    var g = profiling::Graph {}; g.table(1); g.table(1); g.table(1);
    g.relation(0, 1, 0); g.add(0, 0, 1); g.add(0, 0, 2); g.relation(1, 2, 0); g.add(0, 0, 0);
    var ids = profiling::Identities {}; ids.record("a"); ids.record(""); ids.record("s");
    let specs = [game::TableSpec { "A", 0, "uses:ref|out" }, game::TableSpec { "B", 0, "has:ref|out" }, game::TableSpec { "C", 0, "Id:ref|string" }];
    let inputs = [knowledge::Input { "A", 1, "ok" }, knowledge::Input { "B", 1, "ok" }, knowledge::Input { "C", 1, "ok" }];
    var index = storage::Index {}; var v = knowledge::View { g, ids, specs, inputs, "", index };
    fn accepts(rule: u8[:]) -> bool { var db = profiling::Logic {}; var bindings: i32[>..] = []; return v.compile_rules(db, rule, bindings); }
    let program = "A/@grants/C ?a ?s A/uses/B ?a ?m B/has/C ?m ?s";
    t.truth(accepts(program));
    t.truth(!accepts("A/@grants/C ?a ?s A/uses/B ?a ?s"));
    t.truth(!accepts("A/@grants/C ?a ?s A/uses/B ?a ?m B/missing/C ?m ?s"));
    t.truth(!accepts("A/uses/B ?a ?m A/uses/B ?a ?m"));
    t.truth(!accepts("A/@grants/C ?a ?s A/@fake/C ?a ?s"));
    let result = v.proofs(program, 0);
    t.contains(result, "\tA/@grants/C\tC:#0\t0\ttrue\ttrue\t1\n");
    t.contains(result, "edge\t0\t0\tA\t0\t0\t1\tB\t0\n");
    t.contains(v.proofs(program, 2), "\tA/@grants/C\tC:#0\t0\ttrue\tfalse\t0\n");
}
