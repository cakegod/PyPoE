import game from "../game";
import formats from "../formats";
import binary;
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn sample(root_count: i64, edge_count: i64, curve: u32 = 0) -> u8[>..] {
    var b: u8[>..] = [7, 8, 2, 1, 6];
    binary::write_u32le(b, root_count as u32);
    for i in root_count {
        binary::write_u32le(b, if i == 0 { 12 } else { i as u32 });
        binary::write_u32le(b, curve);
    }
    binary::write_u32le(b, 2);
    for g in 2 {
        binary::write_f32le(b, 2.5); binary::write_f32le(b, -4.0); binary::write_u32le(b, 1);
        b.append("abcde");  // Five padding bytes, not part of the node count.
        binary::write_u32le(b, if g == 0 { 0 } else { 2 });
    }
    binary::write_u32le(b, 12); binary::write_u32le(b, 2); binary::write_u32le(b, 3); binary::write_u32le(b, edge_count as u32);
    for i in edge_count { binary::write_u32le(b, (34 + i) as u32); binary::write_i32le(b, (-i - 1) as i32); }
    binary::write_u32le(b, 0xffffffff); binary::write_u32le(b, 4); binary::write_u32le(b, 5); binary::write_u32le(b, 1);
    binary::write_u32le(b, 0xffffffff); binary::write_i32le(b, -2147483648);
    return b;
}

fn check<T>(t: T&, raw: u8[:], root_count: i64, edges: i64) {
    var warnings: u8[>..] = [];
    var groups = 0;
    var nodes = 0;
    fn on_group(id: i64, group: formats::PassiveGroup) {
        t.equal(id, groups);
        t.equal(group.x, 2.5);
        t.equal(group.y, -4.0);
        t.equal(group.flag, 1);
        t.equal(group.node_count, if id == 0 { 0 } else { 2 });
        groups++;
    }
    let graph, error = formats::visit_passive_graph(raw, warnings, on_group) { g, n =>
        t.equal(g, 1);
        let is_first = nodes == 0;
        t.equal(n.skill, if is_first { 12 as u32 } else { 0xffffffff as u32 });
        t.equal(n.radius, if is_first { 2 } else { 4 });
        t.equal(n.position, if is_first { 3 } else { 5 });
        var j = 0;
        formats::psg_edges(n) { e =>
            if is_first {
                t.equal(e.target, (34 + j) as u32);
                t.equal(e.spline, -j - 1);
            } else {
                t.equal(e.target, 0xffffffff as u32);
                t.equal(e.spline, -2147483648);
            }
            j++;
        };
        t.equal(j, if is_first { if edges <= 1000 { edges } else { 0 } } else { 1 });
        nodes++;
    };
    if error.len != 0 { t.fail(error); }
    t.equal(graph.major, 7);
    t.equal(graph.minor, 8);
    t.equal(graph.orbits.len, 2);
    t.equal(graph.orbits[0], 1);
    t.equal(graph.orbits[1], 6);
    t.equal(graph.group_count, 2);
    t.equal(warnings, if edges > 1000 { "Skipping 1001 connections for passive 12\n" } else { "" });
    var roots = 0;
    formats::psg_roots(graph) { r =>
        t.equal(r, if roots == 0 { 12 as u32 } else { roots as u32 });
        roots++;
    };
    t.equal(roots, root_count);
    t.equal(groups, 2);
    t.equal(nodes, 2);
}

fn edge_limit_case<T>(t: T&, n: i64) {
    var bytes = sample(n % 2, n);
    check(t, bytes, n % 2, n);
    if n > 0 {
        var warnings: u8[>..] = [];
        let graph, error = formats::parse_passive_graph(bytes[..bytes.len - 25], warnings);
        t.equal(error, "Truncated connections for passive 12");
        t.equal(warnings.len, 0);
        t.equal(graph.group_count, 0);
    }
    bytes.append("ignored");
    check(t, bytes, n % 2, n);
}

fn test_passive_graph_edge_limits(t: Test&) {
    for n in [0, 1, 1000, 1001] {
        t.named(str("edges", n)) { edge_limit_case(t, n); };
    }
    t.named("root_limit") { check(t, sample(1000, 1), 1000, 1); };
}

fn test_passive_graph_errors(t: Test&) {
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
        if err.len == 0 { t.fail(str("partial graph returned at end ", end)); }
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
    if walk_err.len > 0 { t.fail(walk_err); }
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
    if bits_error.len != 0 { t.fail(bits_error); }
    let empty: u8[11] = [0; 11];
    let zero, err = formats::parse_passive_graph(empty, warnings);
    if err.len != 0 { t.fail(err); }
    t.equal(zero.group_count, 0);
}

fn test_passive_icons(t: Test&) {
    t.equal(game::passive_icon("Art/2DArt/SkillIcons/passives/Warbringer/Jade.dds"), "Jade (Warbringer)");
    t.equal(game::passive_icon("Art/2DArt/SkillIcons/passives/Jade.dds"), "Jade");
    t.equal(game::passive_icon("Other/Jade.dds"), "Jade");
}
