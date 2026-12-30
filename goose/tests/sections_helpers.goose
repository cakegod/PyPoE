import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing;

fn check_text<T>(t: T&, actual: u8[:], wanted: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, wanted, "", Site { file, line });
}

fn display(groups: SkillSections&, order: i64[:]) -> u8[>..] {
    var sorted: i64[>..] = [];
    groups.display_order(order, sorted);
    var out: u8[>..] = [];
    for i in sorted { gem_comma(out, groups.items[i].text); }
    return out;
}
