import game from "../game";
import profiling from "../profiling";
import testing from "../../tools/vendor/goose-test/testing";

fn test_blind_recovery(t: Test&) {
    let rows = [10, 10, 10, 9, 0, -1];
    let observations = [profiling::Example { 0, 0, 1, false, 0, 9, 8, 0 },
                          profiling::Example { 0, 1, 1, false, 0, 9, 7, 0 }];
    let prior = profiling::train(rows.len, observations, 0);
    let guess = profiling::predict(rows, prior, 0, false, 0, 9, 8);
    t.equal(guess.candidates, 2);
    t.equal(guess.tightest, -1);
    t.is_false(guess.accept);
    t.equal(guess.top[0].score, guess.top[1].score);
    let local = profiling::predict(rows, prior, 0, true, 0, 9, 1);
    t.equal(local.candidates, 1);
    t.equal(local.top[0].id, 0);
    t.truth(local.accept);
    t.equal(profiling::predict(rows, prior, 0, false, 0, 10, 2).candidates, 0);
    t.equal(profiling::predict(rows, prior, 0, false, -1, 2, 2).candidates, 0);
}

fn test_reciprocal_evidence(t: Test&) {
    let rows = [10, 10, 10];
    let other = [profiling::Example { 2, 0, 0, false, 0, 9, 9, 0 }];
    let prior = profiling::train(rows.len, other, 0);
    let guess = profiling::predict(rows, prior, 0, false, 0, 9, 8);
    t.equal(guess.top[0].id, 2);
    t.truth(guess.accept);
    t.is_false(profiling::predict(rows, prior, 0, false, 9, 9, 1).accept);
}

fn test_recovery_cutoffs(t: Test&) {
    let rows = [10; 8];
    let prior = [profiling::Prior {}; 8];
    let guess = profiling::predict(rows, prior, 0, false, 1, 9, 8);
    t.is_false(guess.hit(1, 1));
    t.is_false(guess.hit(1, 5));
    var m = profiling::Metrics {};
    m.record(profiling::Example { 0, 0, 1, false, 1, 9, 8, 0 }, guess);
    m.record(profiling::Example { 0, 1, 1, false, 0, 0, 0, 0 }, guess);
    m.record(profiling::Example { 0, 2, 1, false, 1, 9, 8, 1 }, guess);
    t.equal(m.skipped, 2);
    t.equal(m.tested, 1);
    t.equal(m.accepted, 0);
}

fn test_recovery_disagreement(t: Test&) {
    let rows = [10, 10, 100];
    let prior = [profiling::Prior {}; 3];
    let guess = profiling::predict(rows, prior, 0, false, 0, 9, 6);
    t.equal(guess.tightest, 1);
    t.truth(guess.accept);
    var m = profiling::Metrics {};
    m.record(profiling::Example { 0, 0, 2, false, 0, 9, 6, 0 }, guess);
    t.equal(m.accepted, 1);
    t.equal(m.wrong, 1);
    t.equal(m.first, 0);
    t.equal(m.five, 1);
}
