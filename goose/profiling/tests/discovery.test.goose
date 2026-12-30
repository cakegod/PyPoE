import profiling from "..";
import game from "../../game";
import fixtures_dat from "../../tests/fixtures_dat";
import testing;
import std;

fn dependencies(t: Test&) {
    let x: i32[5] = [0, 0, 1, 1, -1]; let y: i32[5] = [0, 1, 1, 0, 0];
    let costs = profiling::information_costs(5);
    let together = profiling::association(x, x, costs);
    t.equal(together.rows, 4); t.equal(together.pairs, 2); t.equal(together.forward.first, -1);
    t.check(together.bits > 0.999 && together.bits < 1.001);
    let separate = profiling::association(x, y, costs);
    t.equal(separate.pairs, 4); t.equal(separate.forward.first, 0); t.equal(separate.forward.second, 1);
    t.equal(separate.reverse.first, 1); t.equal(separate.reverse.second, 2); t.check(abs(separate.bits) < 0.0001);
    t.check(separate.gain < 0.0);
}
fn one_way_dependency(t: Test&) {
    let x: i32[6] = [0, 0, 1, 1, 2, 2]; let y: i32[6] = [0, 0, 1, 1, 0, 0];
    let costs = profiling::information_costs(6);
    let r = profiling::association(x, y, costs);
    t.equal(r.forward.first, -1); t.equal(r.reverse.second, 4); t.equal(r.pairs, 3);
    let none: i32[6] = [-1; 6]; let empty = profiling::association(x, none, costs);
    t.equal(empty.rows, 0); t.equal(empty.bits, 0.0);
}
fn category_values(t: Test&) {
    let fields = game::layout("Label:ref|string Link:ref|out", 8);
    var f = Fake {}; f.fake_init(24);
    for key, i in ["abc", "abc", "xyz", ""] {
        f.fake_row(); f.fake_text(i, 0, key); f.fake_ref(i, 8, if i == 2 { 0xffffffff } else { i % 2 });
    }
    f.fake_finish(); let table = game::open_dat(f.data, fields, 8);
    let names = profiling::categories(table, fields[0]); let refs = profiling::categories(table, fields[1]);
    t.equal(names[0], names[1]); t.check(names[1] != names[2]); t.check(names[3] >= 0);
    t.equal(refs[2], -1); t.equal(refs[1], refs[3]);
}
