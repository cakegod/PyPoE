import game from "../game";
import binary;
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn assert_ordered<T>(t: T&, left: i64, right: i64) {
    t.truth(left < right);
    t.truth(left <= right);
    t.truth(left != right);
    t.truth(!(left > right));
    t.truth(!(left >= right));
    t.truth(!(left == right));
}

fn test_dat_order(t: Test&) {
    // Reverse the targets on disk: pointer order must not decide value order.
    let fields = game::layout("A:int B:int C:int Target:ref|int First:ref|string Last:ref|string Word:ref|string Left:ref|list|int Right:ref|list|int", 4);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    for value in [-42, 5, 1337, 8, 30, 24, 12, 3, 48, 3, 36] { binary::write_i32le(data, value as i32); }
    data.resize(data.len + 8, 0xbb);
    binary::write_i32le(data, 1337);
    for unit in [116, 101, 115, 116, 0, 0, 122, 0, 0, 97, 0, 0] { binary::write_u16le(data, unit as u16); }
    for value in [3, 2, 1, 1, 2, 3] { binary::write_i32le(data, value as i32); }
    let table = game::open_dat(data, fields, 4);
    let c0 = table.cells(0, fields[0]);
    let c1 = table.cells(0, fields[1]);
    let c2 = table.cells(0, fields[2]);
    let c3 = table.cells(0, fields[3]);
    t.truth(!c0.missing(0));
    t.truth(!c1.missing(0));
    t.truth(!c2.missing(0));
    t.truth(!c3.missing(0));
    t.equal(c0.integer(0), -42);
    t.equal(c1.integer(0), 5);
    t.equal(c2.integer(0), 1337);
    t.equal(c3.integer(0), 1337);
    assert_ordered(t, c0.integer(0), c1.integer(0));
    assert_ordered(t, c1.integer(0), c2.integer(0));
    assert_ordered(t, c0.integer(0), 0);
    assert_ordered(t, c0.integer(0), c3.integer(0));
    let a, first = table.text(0, fields[4]);
    let z, last = table.text(0, fields[5]);
    let text, word = table.text(0, fields[6]);
    t.truth(first);
    t.truth(last);
    t.truth(word);
    t.equal(a, "a");
    t.equal(z, "z");
    t.equal(text, "test");
    assert_ordered(t, compare(a, z), 0);
    assert_ordered(t, compare(a, "test"), 0);
    assert_ordered(t, compare(a, text), 0);
    // All list elements in these cases fit in one byte. Compare the decoded
    // sequences with the standard lexicographic comparator, not packed data.
    let left_cells, left_ok = table.list(0, fields[7]);
    let right_cells, right_ok = table.list(0, fields[8]);
    t.truth(left_ok);
    t.truth(right_ok);
    var left: u8[>..] = [];
    for j in left_cells.count { left.push(left_cells.integer(j) as u8); }
    var right: u8[>..] = [];
    for j in right_cells.count { right.push(right_cells.integer(j) as u8); }
    t.equal(left, "\x01\x02\x03");
    t.equal(right, "\x03\x02\x01");
    assert_ordered(t, compare(left, right), 0);
    assert_ordered(t, compare(left, "\x08"), 0);
}
