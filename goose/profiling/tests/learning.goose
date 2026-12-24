import game from "../../game";
import profiling from "..";
import testing from "../../../tools/vendor/goose-test/testing";
import std;

fn test_masking_and_holdout(t: Test&) {
    var data = profiling::Panel {};
    let rows = "I:a\tclass\tC:X\nI:a\tsynonym\tC:X\nI:a\tself\tI:a\nI:a\tname\t=hidden\nI:a\ttag\tT:one\nI:a\ttag\tT:one\nI:b\tclass\tC:Y\nI:b\ttag\tT:two\n";
    t.truth(data.sample(rows, "I", "class", "C:X", false));
    t.truth(data.sample("I:a\tclass\tC:Y\nI:c\ttag\tT:one\nI:c\tclass\tC:X\nI:d\tclass\tC:X\nI:d\tclass\tC:Y\n", "I", "class", "C:X", true));
    t.equal(data.entities.len, 4); t.equal(data.entities[0].label, 1); t.equal(data.entities[2].label, 1);
    t.equal(data.entities[3].label, -2); t.equal(data.contacts.len, 3);
    let vectors = data.embed(); t.equal(vectors[0], vectors[2]);
    let groups = data.communities(); t.equal(groups[0], groups[2]); t.truth(groups[0] != groups[1]);
}
fn test_learning(t: Test&) {
    var data = profiling::Panel {};
    let rows = "I:a\tclass\tC:X\nI:a\ttag\tT:one\nI:b\tclass\tC:X\nI:b\ttag\tT:one\nI:c\tclass\tC:Y\nI:c\ttag\tT:two\nI:d\tclass\tC:Y\nI:d\ttag\tT:two\n";
    t.truth(data.sample(rows, "I", "class", "C:X", false));
    let model = data.learn(); t.truth(model.positive >= 2); t.equal(model.negative, 0);
    let vectors = data.embed(); let net = data.fit(vectors);
    t.truth(net.score(vectors[0]) > net.score(vectors[3]));
}
