import profiling from "..";
import game from "../../game";
import fixtures_dat from "../../tests/fixtures_dat";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_align_ids(t: Test&) {
    let fields = game::layout("Id:ref|string Link:ref|out", 8);
    var a = Fake {}; var b = Fake {};
    a.fake_init(24); b.fake_init(24);
    for id, row in ["A", "B", "C", "D"] {
        a.fake_row(); a.fake_text(row, 0, id); a.fake_ref(row, 8, row);
    }
    for id, row in ["X", "B", "A", "C"] {
        b.fake_row(); b.fake_text(row, 0, id); b.fake_ref(row, 8, row);
    }
    a.fake_finish(); b.fake_finish();
    let old = game::open_dat(a.data, fields, 8);
    let now = game::open_dat(b.data, fields, 8);
    var mapping: i32[>..] = [];
    let aligned = profiling::align(old, now, mapping);
    t.truth(aligned.valid);
    t.equal(aligned.moved, 2);
    t.equal(aligned.removed, 1);
    t.equal(aligned.added, 1);
    t.equal(mapping[0], 2);
    t.equal(mapping[3], -1);
    var moves:  profiling::Move[>..] = [];
    var stable: i32[>..]             = [];
    let same = profiling::changes(old, now, fields[1], mapping, moves, stable);
    t.equal(stable.len, 1); t.equal(stable[0], 1);
    t.equal(same, 1);
    t.equal(moves.len, 2);
    t.equal(moves[1].before, 2);
    t.equal(moves[1].after, 3);
}

fn test_movement_cutoff(t: Test&) {
    let moves = [profiling::Move { 0, 3 }, profiling::Move { 1, 2 }, profiling::Move { 2, 1 }];
    let rows = [4, 4, 4];
    let ends = [0, 4, 8];
    var mapping: i32[8] = [3, 2, 1, 0, 0, 1, 2, 3];
    let winner = profiling::movement(rows, ends, mapping, moves, 0, 3);
    t.equal(winner.id, 1);
    t.equal(winner.support, 3);
    t.truth(winner.accept);
    t.is_false(profiling::movement(rows, ends, mapping, moves[..2], 0, 3).accept);
    mapping[4] = 3; mapping[5] = 2;
    t.is_false(profiling::movement(rows, ends, mapping, moves, 0, 3).accept);
    mapping[6] = 1;
    t.is_false(profiling::movement(rows, ends, mapping, moves, 0, 3).accept);
}

fn test_reject_ambiguous_identity(t: Test&) {
    let fields = game::layout("Id:ref|string", 8);
    var f = Fake {};
    f.fake_init(8);
    for i in 2 { f.fake_row(); f.fake_text(i, 0, "same"); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    var mapping: i32[>..] = [];
    t.is_false(profiling::align(table, table, mapping).valid);
    t.equal(mapping.len, 0);
}

fn test_distinct_changes(t: Test&) {
    let fields = game::layout("Id:int Link:ref|out", 8);
    var a = Fake {}; var b = Fake {};
    a.fake_init(20); b.fake_init(20);
    for i in 4 {
        a.fake_row(); a.fake_int(i, 0, i); a.fake_ref(i, 4, 5);
        b.fake_row(); b.fake_int(i, 0, i); b.fake_ref(i, 4, 7);
    }
    a.fake_finish(); b.fake_finish();
    let old = game::open_dat(a.data, fields, 8);
    let now = game::open_dat(b.data, fields, 8);
    var mapping: i32[>..] = [];
    let joined = profiling::align(old, now, mapping);
    t.truth(joined.valid);
    var moves: profiling::Move[>..] = [];
    t.equal(profiling::changes(old, now, fields[1], mapping, moves), 0);
    t.equal(moves.len, 1);
}

fn test_historical_override(t: Test&) {
    let rows = [5, 6, 7, 8, 9, 10, 11];
    let prior = [profiling::Prior {}; 7];
    var guess = profiling::predict(rows, prior, 0, false, 0, 4, 5);
    guess.promote(6);
    t.truth(guess.hit(6, 1));
    t.truth(guess.hit(4, 5));
    t.is_false(guess.hit(5, 5));
    guess.promote(2);
    t.truth(guess.hit(2, 1));
    t.equal(guess.top[1].id, 6);
    t.equal(guess.top[2].id, 1);
    t.equal(guess.top[3].id, 3);
}

fn test_patch_cells(t: Test&) {
    let fields = game::layout("Label:ref|string Link:ref|out Value:int", 8);
    var f = Fake {}; f.fake_init(28);
    for label, i in ["same", "same", "other"] {
        f.fake_row(); f.fake_text(i, 0, label); f.fake_ref(i, 8, i); f.fake_int(i, 24, i);
    }
    f.fake_finish();
    let data = game::open_dat(f.data, fields, 8);
    let mapping: i32[3] = [1, 0, -1];
    let target = profiling::Anchor { mapping, 3 };
    t.truth(profiling::compare_cell(data, 0, fields[0], data, 1, fields[0], null) == profiling::Delta.Same);
    t.truth(profiling::compare_cell(data, 0, fields[0], data, 2, fields[0], null) == profiling::Delta.Changed);
    t.truth(profiling::compare_cell(data, 0, fields[1], data, 1, fields[1], target) == profiling::Delta.Same);
    t.truth(profiling::compare_cell(data, 0, fields[1], data, 0, fields[1], target) == profiling::Delta.Changed);
    t.truth(profiling::compare_cell(data, 2, fields[1], data, 2, fields[1], target) == profiling::Delta.Changed);
    t.truth(profiling::compare_cell(data, 0, fields[1], data, 1, fields[1], null) == profiling::Delta.Unknown);
    t.truth(profiling::compare_cell(data, 0, fields[2], data, 1, fields[2], null) == profiling::Delta.Changed);
}

fn test_patch_lists(t: Test&) {
    let fields = game::layout("Refs:ref|list|ref|out", 8);
    var f = Fake {}; f.fake_init(16);
    for count, i in [2, 2, 1, 0] {
        f.fake_row(); f.fake_ref(i, 0, count); f.fake_ref(i, 8, 8 + 32 * i);
    }
    f.payload.resize(104, 0);
    for n, i in [0, 1, 1, 0, 7] { put_u64(f.payload[..], 8 + 16 * i, n); }
    f.fake_finish();
    let data = game::open_dat(f.data, fields, 8);
    let mapping: i32[2] = [1, 0];
    let target = profiling::Anchor { mapping, 2 };
    let c = fields[0];
    t.truth(profiling::compare_cell(data, 0, c, data, 1, c, target) == profiling::Delta.Same);
    t.truth(profiling::compare_cell(data, 0, c, data, 0, c, target) == profiling::Delta.Changed);
    t.truth(profiling::compare_cell(data, 0, c, data, 3, c, target) == profiling::Delta.Changed);
    t.truth(profiling::compare_cell(data, 2, c, data, 2, c, target) == profiling::Delta.Unknown);
    t.truth(profiling::compare_cell(data, 2, c, data, 3, c, target) == profiling::Delta.Unknown);
    t.truth(profiling::placeholder("Unknown42")); t.truth(profiling::placeholder("Flag0"));
    t.truth(profiling::placeholder("Data1")); t.is_false(profiling::placeholder("DataVersion"));
}

fn test_trace_row(t: Test&) {
    let rows: i32[4] = [2, 1, -1, 0];
    t.equal(profiling::trace_row(rows, 0, 2), "match");
    t.equal(profiling::trace_row(rows, 0, 0), "different");
    t.equal(profiling::trace_row(rows, 1, 1), "match");
    t.equal(profiling::trace_row(rows, 2, 2), "removed");
    t.equal(profiling::trace_row(rows, 4, 1), "outside");
    t.equal(profiling::trace_row(rows, -1, 1), "outside");
}

fn test_unmoved_counterexamples(t: Test&) {
    let mapping: i32[5] = [0, 3, -1, 1, 4];
    let stable:  i32[5] = [0, 1, 2, 4, 8];
    let audit = profiling::counterexamples(mapping, stable);
    t.equal(audit.agree, 2); t.equal(audit.unknown, 2); t.equal(audit.disagree, 1);
    t.equal(audit.first, 1); t.equal(audit.expected, 3);
}

fn test_disjoint_intervals(t: Test&) {
    var s = profiling::Timeline {};
    s.observe("Level\t=4"); s.observe("Stat1\tStat:A");
    s.build++; s.observe("Level\t=4"); s.observe("Stat1\tStat:B");
    s.build++; s.build++; s.observe("Level\t=4"); s.build++; s.observe("Level\t=4");
    t.equal(s.runs.len, 4); t.equal(s.runs[0].start, 0); t.equal(s.runs[0].stop, 1);
    t.equal(s.runs[1].stop, 0); t.equal(s.runs[2].start, 1); t.equal(s.runs[3].start, 3);
    t.equal(s.runs[3].stop, 4); t.equal(s.runs[3].fact, "Level\t=4");
}

fn test_blind_neighborhoods(t: Test&) {
    var a = profiling::Shapes {}; var b = profiling::Shapes {};
    a.add_shape("one", "Stat1:X"); a.add_shape("two", "Stat1:Y"); a.add_shape("three", "Stat1:Z"); a.add_shape("no_features", "");
    b.add_shape("three", "Stat1:Z"); b.add_shape("other", "Stat1:X"); b.add_shape("two", "Stat1:Y"); b.add_shape("duplicate", "Stat1:Y");
    t.equal(a.match_shape(0, b), 1); t.equal(a.match_shape(1, b), -1); t.equal(a.match_shape(2, b), 0);
    t.equal(a.match_shape(3, b), -1); t.equal(b.match_shape(2, a), -1); t.equal(b.match_shape(3, a), -1);
}
