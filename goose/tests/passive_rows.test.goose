import formats from "../formats";
import game from "../game";
import binary;
import std;
import testing;
import .passive_rows_helpers;

fn passive_rows(t: Test&) {
    let raw = graph_bytes();
    var warnings: u8[>..]  = [];
    var wanted:   u32[>..] = [];
    fn no_group(id: i64, v: formats::PassiveGroup) {}
    let graph, error = formats::visit_passive_graph(raw, warnings, no_group) { id, node =>
        formats::psg_edges(node) { edge => wanted.push(edge.target); };
    };
    if error.len != 0 { t.check(false, error); }
    t.equal(wanted.len, 6);
    t.equal(warnings.len, 0);
    t.it("word4") { check_passive_word(t, 4, wanted[..]); };
    t.it("word8") { check_passive_word(t, 8, wanted[..]); };
}
