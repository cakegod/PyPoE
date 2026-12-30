import formats from "../../formats";
import gems from "../../gems";
import source from "../../source";
import storage from "../../storage";
import knowledge from "..";
import game from "../../game";
import profiling from "../../profiling";
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_build_order(t: Test&) {
    t.truth(knowledge::later(2, "1.0.0.5.3", 2, "1.0.1.2.2"));
    t.truth(!knowledge::later(1, "1.0.0.5.3", 2, "1.0.1.2.2"));
    t.truth(!knowledge::later(2, "1.0.1.2.2", 2, "1.0.0.5.3"));
    t.truth(!knowledge::later(2, "1.0.1.2.2", 2, "1.0.1.2.2"));
}
fn test_investigations(t: Test&) {
    let report = "coverage\tItem\t1\tUnknown7\tnone\t\t101\t1\t0\t0\t0\t-1\t-1\t0\tint\t1\t101\ncoverage\tItem\t2\tKeys2\tunbound\t\t30\t1\t0\t0\t0\t-1\t-1\t0\tref|out\t10\t4\ncoverage\tItem\t3\tId\tnone\t\t101\t0\t0\t0\t0\t-1\t-1\t0\tref|string\t101\t1\n";
    let findings = knowledge::triage(report);
    t.equal(findings.len, 2); t.equal(findings[0].name, "Keys2"); t.equal(findings[0].minority, 26);
    t.equal(findings[1].reason, "unknown_name");
}
fn test_inventory_classification(t: Test&) {
    t.equal(knowledge::resource("metadata/items/test.it"), "template");
    t.equal(knowledge::resource("metadata/tree.psg"), "tree");
    t.equal(knowledge::resource("data/statdescriptions/test.csd"), "description");
    t.equal(knowledge::resource("data/balance/test.datc64"), "dat");
    t.equal(knowledge::resource("data/balance/test.other"), "other");
}
