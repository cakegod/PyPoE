import game from "../../game";
import profiling from "..";
import testing from "../../../tools/vendor/goose-test/testing";
import std;

fn test_join_and_updates(t: Test&) {
    var db = profiling::Logic {};
    t.truth(db.program("grant ?x ?s implicit ?x ?m stat ?m ?s\n"));
    t.truth(db.ingest("I:a\timplicit\tM:a\nI:a\timplicit\tM:a\nI:a\timplicit\tM:b\nM:a\tstat\tS:x\nM:b\tstat\tS:x\n"));
    db.close_rules();
    let hit = db.lookup("grant", "I:a", "S:x"); t.truth(hit >= 0); t.truth(db.rows[hit].live);
    t.equal(db.terms.len, 2); t.equal(db.ways(hit), 3);
    let first = db.lookup("implicit", "I:a", "M:a");
    db.change(first, -1); t.equal(db.ways(hit), 2);
    db.change(first, -1); t.equal(db.ways(hit), 1);
    db.change(db.lookup("stat", "M:b", "S:x"), -1); t.is_false(db.rows[hit].live);
    db.change(first, 1); t.truth(db.rows[hit].live);
}
fn test_recursive_retraction(t: Test&) {
    var db = profiling::Logic {};
    t.truth(db.program("reach ?x ?y edge ?x ?y\nreach ?x ?z reach ?x ?y edge ?y ?z\n"));
    t.truth(db.ingest("N:a\tedge\tN:b\nN:b\tedge\tN:c\nN:c\tedge\tN:b\n"));
    db.close_rules();
    let hit = db.lookup("reach", "N:a", "N:c"); t.truth(db.rows[hit].live);
    t.equal(db.ways(hit), -1);
    db.change(db.lookup("edge", "N:a", "N:b"), -1);
    t.is_false(db.rows[hit].live); t.truth(db.rows[db.lookup("reach", "N:b", "N:c")].live);
}
fn test_safe_rules(t: Test&) {
    var unsafe = profiling::Logic {}; t.is_false(unsafe.program("p ?x ?z x ?x ?y"));
    var db = profiling::Logic {};
    t.truth(db.program("loop ?a =true edge ?a ?a\nqualified ?a ?c edge ?a ?b edge ?b ?c ok ?c =1\n"));
    t.truth(db.ingest("N:a\tedge\tN:b\nN:b\tedge\tN:b\nN:b\tok\t=1")); db.close_rules();
    t.equal(db.lookup("loop", "N:a", "=true"), -1);
    t.truth(db.lookup("qualified", "N:a", "N:b") >= 0);
}

fn test_recipe_plan(t: Test&) {
    var db = profiling::Logic {};
    t.truth(db.program("obtain ?x =yes input ?x ?a obtain ?a =yes extra ?x ?b obtain ?b =yes\n"));
    t.truth(db.ingest("I:c\tinput\tI:a\nI:c\textra\tI:b\nI:a\tobtain\t=yes\nI:b\tobtain\t=yes\nI:c\tobtain\t=yes\n"));
    db.close_rules();
    let target = db.lookup("obtain", "I:c", "=yes");
    let costs: i64[5] = [0, 0, 2, 4, 9]; let routes = db.cheapest(costs);
    t.equal(routes[target].cost, 6); t.equal(routes[target].term, 0);
    db.change(2, -1); let other = db.cheapest(costs); t.equal(other[target].cost, 9);
    db.change(target, -1); let none = db.cheapest(costs); t.equal(none[target].cost, -1);
}

fn test_truth_maintenance(t: Test&) {
    var db = profiling::Logic {}; t.truth(db.program("can ?a ?b client ?a ?b"));
    t.truth(db.ingest("I:a\tclient\tI:b\nI:a\t!can\tI:b\n")); db.close_rules();
    t.equal(db.verdict("can", "I:a", "I:b"), "conflicting");
    db.change(db.lookup("client", "I:a", "I:b"), -1); t.equal(db.verdict("can", "I:a", "I:b"), "refuted");
    db.change(db.lookup("!can", "I:a", "I:b"), -1); t.equal(db.verdict("can", "I:a", "I:b"), "unknown");
    db.change(db.lookup("client", "I:a", "I:b"), 1); t.equal(db.verdict("can", "I:a", "I:b"), "supported");
}
