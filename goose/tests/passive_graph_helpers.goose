import game from "../game";
import formats from "../formats";
import binary;
import std;
import testing;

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
    if error.len != 0 { t.check(false, error); }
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
