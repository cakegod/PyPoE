import game from "../game";
import binary;
import std;

fn less(left: i64, right: i64) {
    if !(left < right) || !(left <= right) || left == right || !(left != right) || left > right || left >= right { abort("DAT value order"); }
}

fn main() {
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
    fn number(i: i64) -> i64 {
        let cell = table.cells(0, fields[i]);
        if cell.missing(0) { abort(fields[i].name); }
        return cell.integer(0);
    }
    if number(0) != -42 || number(1) != 5 || number(2) != 1337 || number(3) != 1337 { abort("integer targets"); }
    less(number(0), number(1));
    less(number(1), number(2));
    less(number(0), 0);
    less(number(0), number(3));
    let a, first = table.text(0, fields[4]);
    let z, last = table.text(0, fields[5]);
    let text, word = table.text(0, fields[6]);
    if !first || !last || !word || a != "a" || z != "z" || text != "test" { abort("string targets"); }
    less(compare(a, z), 0);
    less(compare(a, "test"), 0);
    less(compare(a, text), 0);
    // All list elements in these cases fit in one byte. Compare the decoded
    // sequences with the standard lexicographic comparator, not packed data.
    fn sequence(i: i64) -> u8[>..] {
        let cells, ok = table.list(0, fields[i]);
        if !ok { abort(fields[i].name); }
        var decoded: u8[>..] = [];
        for j in cells.count { decoded.push(cells.integer(j) as u8); }
        return decoded;
    }
    let left = sequence(7);
    let right = sequence(8);
    if left != "\x01\x02\x03" || right != "\x03\x02\x01" { abort("list targets"); }
    less(compare(left, right), 0);
    less(compare(left, "\x08"), 0);
}
