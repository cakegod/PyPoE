import game from "../game";
import formats from "../formats";
import binary;
import std;
import testing;
import .passive_graph_helpers;

fn passive_graph_edge_limits(t: Test&) {
    for n in [0, 1, 1000, 1001] {
        t.it(str("edges", n)) { edge_limit_case(t, n); };
    }
    t.it("root_limit") { check(t, sample(1000, 1), 1000, 1); };
}

fn passive_graph_errors(t: Test&) {
    var warnings: u8[>..] = [];
    let too_many = sample(1001, 0);
    let no_graph, too_many_error = formats::parse_passive_graph(too_many[..9], warnings);
    t.equal(too_many_error, "root_length is unrealistically large at 1001");
    let bad_root = sample(1, 0, 1);
    let no_root, root_error = formats::parse_passive_graph(bad_root, warnings);
    t.equal(root_error, "Unknown extra value 1 set for root passive 12 at offset 9");
    let bytes = sample(1, 1);
    let good, error = formats::parse_passive_graph(bytes, warnings);
    for end in bytes.len {
        let partial, err = formats::parse_passive_graph(bytes[..end], warnings);
        if err.len == 0 { t.check(false, str("partial graph returned at end ", end)); }
        t.equal(partial.group_count, 0);
        t.equal(partial.roots.len, 0);
    }
    t.equal(good.group_count, 2);
    t.equal(good.roots.len, 8);
    var kept_nodes = 0;
    fn keep_group(id: i64, v: formats::PassiveGroup) {}
    let used, walk_err = formats::psg_groups(good, warnings, keep_group) { id, n =>
        t.equal(id, 1);
        t.equal(n.edges.len, 8);
        kept_nodes++;
    };
    if walk_err.len > 0 { t.check(false, walk_err); }
    t.equal(used, good.groups.len);
    t.equal(kept_nodes, 2);
    t.equal(binary::u32le(good.roots, 0), 12 as u32);
    var floats = sample(1, 0);
    // First group begins at offset 21: negative zero and a NaN payload.
    floats[21] = 0; floats[22] = 0; floats[23] = 0; floats[24] = 128;
    floats[25] = 0x34; floats[26] = 0x12; floats[27] = 0xc0; floats[28] = 0x7f;
    fn check_bits(id: i64, group: formats::PassiveGroup) {
        if id == 0 {
            t.equal(binary::bits_of_f32(group.x), 0x80000000);
            t.equal(binary::bits_of_f32(group.y), 0x7fc01234);
        }
    }
    fn ignore_node(id: i64, n: formats::PassiveNode) {}
    let bits_graph, bits_error = formats::visit_passive_graph(floats, warnings, check_bits, ignore_node);
    if bits_error.len != 0 { t.check(false, bits_error); }
    let empty: u8[11] = [0; 11];
    let zero, err = formats::parse_passive_graph(empty, warnings);
    if err.len != 0 { t.check(false, err); }
    t.equal(zero.group_count, 0);
}

fn passive_icons(t: Test&) {
    t.equal(game::passive_icon("Art/2DArt/SkillIcons/passives/Warbringer/Jade.dds"), "Jade (Warbringer)");
    t.equal(game::passive_icon("Art/2DArt/SkillIcons/passives/Jade.dds"), "Jade");
    t.equal(game::passive_icon("Other/Jade.dds"), "Jade");
}
