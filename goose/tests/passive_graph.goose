import formats from "../formats";
import binary;
import std;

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

fn check(raw: u8[:], root_count: i64, edges: i64) {
    var warnings: u8[>..] = [];
    var groups = 0;
    var nodes = 0;
    fn on_group(id: i64, group: formats::PassiveGroup) {
        if id != groups || group.x != 2.5 || group.y != -4.0 || group.flag != 1 || group.node_count != (if id == 0 { 0 } else { 2 }) { abort("group"); }
        groups++;
    }
    let graph, error = formats::visit_passive_graph(raw, warnings, on_group) { g, n =>
        if g != 1 { abort("parent"); }
        let is_first = nodes == 0;
        if n.skill != (if is_first { 12 as u32 } else { 0xffffffff as u32 }) || n.radius != (if is_first { 2 } else { 4 }) || n.position != (if is_first { 3 } else { 5 }) { abort("node header"); }
        var j = 0;
        formats::psg_edges(n) { e =>
            if is_first {
                if e.target != (34 + j) as u32 || e.spline != -j - 1 { abort("edge"); }
            } else if e.target != 0xffffffff || e.spline != -2147483648 { abort("unsigned target and signed curve"); }
            j++;
        };
        if j != (if is_first { if edges <= 1000 { edges } else { 0 } } else { 1 }) { abort("edge count"); }
        nodes++;
    };
    if error.len != 0 { abort(error); }
    if graph.major != 7 || graph.minor != 8 || graph.orbits.len != 2 || graph.orbits[0] != 1 || graph.orbits[1] != 6 || graph.group_count != 2 { abort("header"); }
    if warnings != (if edges > 1000 { "Skipping 1001 connections for passive 12\n" } else { "" }) { abort("warnings"); }
    var roots = 0;
    formats::psg_roots(graph) { r =>
        if r != (if roots == 0 { 12 } else { roots as u32 }) { abort("root order"); }
        roots++;
    };
    if roots != root_count { abort("root count"); }
    if groups != 2 || nodes != 2 { abort("group/node count"); }
}

fn main() {
    for n in [0, 1, 1000, 1001] {
        var bytes = sample(n % 2, n);
        check(bytes, n % 2, n);
        if n > 0 {
            var warnings: u8[>..] = [];
            let graph, error = formats::parse_passive_graph(bytes[..bytes.len - 25], warnings);
            if error != "Truncated connections for passive 12" || warnings.len != 0 || graph.group_count != 0 { abort("truncated edge span precedes the skip warning"); }
        }
        bytes.append("ignored");
        check(bytes, n % 2, n);
    }
    check(sample(1000, 1), 1000, 1);
    var warnings: u8[>..] = [];
    let too_many = sample(1001, 0);
    let no_graph, too_many_error = formats::parse_passive_graph(too_many[..9], warnings);
    if too_many_error != "root_length is unrealistically large at 1001" { abort("root limit before missing rows"); }
    let bad_root = sample(1, 0, 1);
    let no_root, root_error = formats::parse_passive_graph(bad_root, warnings);
    if root_error != "Unknown extra value 1 set for root passive 12 at offset 9" { abort("root curvature"); }
    let bytes = sample(1, 1);
    let good, error = formats::parse_passive_graph(bytes, warnings);
    for end in bytes.len {
        let partial, err = formats::parse_passive_graph(bytes[..end], warnings);
        if err.len == 0 || partial.group_count != 0 || partial.roots.len != 0 { abort("partial graph returned"); }
    }
    if good.group_count != 2 || good.roots.len != 8 { abort("earlier graph changed"); }
    var kept_nodes = 0;
    fn keep_group(id: i64, v: formats::PassiveGroup) {}
    let used, walk_err = formats::psg_groups(good, warnings, keep_group) { id, n =>
        if id != 1 || n.edges.len != 8 { abort("previous graph lost its connections"); }
        kept_nodes++;
    };
    if walk_err.len > 0 || used != good.groups.len || kept_nodes != 2 || binary::u32le(good.roots, 0) != 12 { abort("previous tree changed"); }
    var floats = sample(1, 0);
    // First group begins at offset 21: negative zero and a NaN payload.
    floats[21] = 0; floats[22] = 0; floats[23] = 0; floats[24] = 128;
    floats[25] = 0x34; floats[26] = 0x12; floats[27] = 0xc0; floats[28] = 0x7f;
    fn check_bits(id: i64, group: formats::PassiveGroup) {
        if id == 0 && (binary::bits_of_f32(group.x) != 0x80000000 || binary::bits_of_f32(group.y) != 0x7fc01234) { abort("float bits"); }
    }
    fn ignore_node(id: i64, n: formats::PassiveNode) {}
    let bits_graph, bits_error = formats::visit_passive_graph(floats, warnings, check_bits, ignore_node);
    if bits_error.len != 0 { abort(bits_error); }
    let empty: u8[11] = [0; 11];
    let zero, err = formats::parse_passive_graph(empty, warnings);
    if err.len != 0 || zero.group_count != 0 { abort("valid empty tree"); }
}
