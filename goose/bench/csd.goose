import std;
import os;
import game from "../game";

fn main() {
    var book = game::Descriptions {};
    // Exercise every group in the shipped PoE 1 overrides with varying rolls.
    let raw = embed_file("../../pypoe/resources/poe1/custom_descriptions.txt");
    if !book.index_utf16("custom", raw, "English") { abort("CSD"); }
    var digest: u64 = 0;
    let start = clock_ns();
    for pass in 5000 {
        for group in book.groups {
            var stats: game::Stat[>..] = [];
            for id, i in group.ids {
                let v = (pass + i * 7) % 211 - 104;
                stats.push(game::Stat { id, v, v });
            }
            var lower: i64[>..] = []; var upper: i64[>..] = [];
            let rule, missing = game::select_rule(group, stats, false, lower, upper);
            digest += (hash(rule.template) >> 32) + missing;
        }
    }
    print(book.groups.len, " groups, ", digest, " digest, ", (clock_ns() - start) / 1000, " us");
}
