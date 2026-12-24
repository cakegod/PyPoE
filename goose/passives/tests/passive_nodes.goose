import binary;
import std;
import nodes from "..";
import formats from "../../formats";
import game from "../../game";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_duplicate_nodes_merge_and_unknown_edges_are_dropped(t: Test&) {
    var raw: u8[>..] = [7, 8, 0];
    binary::write_u32le(raw, 0); binary::write_u32le(raw, 1);
    raw.push_n(0, 17); binary::write_u32le(raw, 5);
    fn node(id: u32, targets: u32[:]) {
        binary::write_u32le(raw, id); binary::write_u32le(raw, 0);
        binary::write_u32le(raw, 0); binary::write_u32le(raw, targets.len as u32);
        for target in targets { binary::write_u32le(raw, target); binary::write_u32le(raw, 0); }
    }
    node(2, [3, 3]); node(3, []); node(5, []); node(4, []); node(2, [5, 3, 99, 5]);
    var tree = game::PassiveTree {}; var requested: u32[>..] = [];
    t.truth(index_passive_nodes(raw, tree, requested));
    t.equal(requested.len, 5); t.equal(tree.rows.len, 4);
    let ids = [2, 3, 5, 4]; for row, i in tree.rows { t.equal(row.id, ids[i] as u32); }
    let merged = tree.connections(2);
    t.equal(merged.len, 3); t.equal(merged[0], 3); t.equal(merged[1], 3); t.equal(merged[2], 5);
    for id in [3, 5] {
        let reverse = tree.connections(id as u32); t.equal(reverse.len, 1); t.equal(reverse[0], 2);
    }
    t.equal(tree.connections(4).len, 0); t.is_false(tree.ids.contains(99));
}
