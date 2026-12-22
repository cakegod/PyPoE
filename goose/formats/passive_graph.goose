namespace formats;
import binary;
import std;

// PSG is walked in file order by the passive exporter. Borrow the validated bytes,
// rather than allocating a nested graph or decoding edge targets the caller skips.
struct PassiveGraph {
    major: u8          = 0, minor: u8 = 0, orbits: const u8[:] = "",
    roots: const u8[:] = "", groups: const u8[:] = "", group_count: u32 = 0,
}
struct PassiveGroup { x: f32, y: f32, flag: u32, node_count: u32 }
struct PassiveNode { skill: u32, radius: u32, position: u32, edges: const u8[:] }
struct PassiveEdge { target: u32, spline: i32 }

// Callbacks see complete records in wire order. Stage their results until error is
// empty, or use parse_passive_graph to validate before walking an untrusted file.
fn visit_passive_graph<G, N>(bytes: u8[:], warnings: u8[>..]&) -> PassiveGraph, u8[] {
    let bad = PassiveGraph {};
    if bytes.len < 3 { return bad, "Truncated PSG header"; }
    let orbit_end = 3 + (bytes[2] as i64);
    let roots, ok = binary::read_u32le(bytes, orbit_end);
    if !ok { return bad, "Truncated PSG orbit or root count"; }
    if roots > 1000 { return bad, str("root_length is unrealistically large at ", roots); }
    let root_start = orbit_end + 4;
    var pos = root_start;
    for i in roots as i64 {
        if bytes.len - pos < 8 { return bad, "Truncated PSG root"; }
        let curve = binary::u32le(bytes, pos + 4);
        if curve != 0 { return bad, str("Unknown extra value ", curve, " set for root passive ", binary::u32le(bytes, pos), " at offset ", pos); }
        pos += 8;
    }
    let group_count, valid = binary::read_u32le(bytes, pos);
    if !valid { return bad, "Truncated PSG group count"; }
    let graph = PassiveGraph { bytes[0], bytes[1], bytes[3..orbit_end], bytes[root_start..pos], bytes[pos + 4..], group_count };
    let used, error = psg_groups(graph, warnings, G, N);
    if error.len != 0 { return bad, error; }
    graph.groups = graph.groups[..used];  // Ignore trailing bytes, as the client reader does.
    return graph, "";
}

fn parse_passive_graph(bytes: u8[:], warnings: u8[>..]&) -> PassiveGraph, u8[] {
    fn no_group(id: i64, group: PassiveGroup) {}
    fn no_node(id: i64, node: PassiveNode) {}
    return visit_passive_graph(bytes, warnings, no_group, no_node);
}

fn psg_roots<F>(graph: PassiveGraph&) {
    for i in graph.roots.len / 8 { F(binary::u32le(graph.roots, i * 8)); }
}

// Group and node callbacks are separate so empty groups are still observable.
// The two callbacks receive the implicit (file-order) group id.
fn psg_groups<G, N>(graph: PassiveGraph&, warnings: u8[>..]&) -> i64, u8[] {
    let raw = graph.groups;
    var pos = 0;
    for g in graph.group_count as i64 {
        if raw.len - pos < 21 { return 0, "Truncated PSG group"; }
        let x = binary::f32_of_bits(binary::u32le(raw, pos));
        let y = binary::f32_of_bits(binary::u32le(raw, pos + 4));
        let group = PassiveGroup { x, y, binary::u32le(raw, pos + 8), binary::u32le(raw, pos + 17) };
        G(g, group);
        pos += 21;
        for n in group.node_count as i64 {
            if raw.len - pos < 16 { return 0, "Truncated PSG node"; }
            let skill = binary::u32le(raw, pos);
            let count = binary::u32le(raw, pos + 12);
            let start = pos + 16;
            let end = start + (count as i64) * 8;
            if end > raw.len { return 0, str("Truncated connections for passive ", skill); }
            if count > 1000 { warnings.append(str("Skipping ", count, " connections for passive ", skill, "\n")); }
            let edges = raw[start..if count > 1000 { start } else { end }];
            N(g, PassiveNode { skill, binary::u32le(raw, pos + 4), binary::u32le(raw, pos + 8), edges });
            pos = end;
        }
    }
    return pos, "";
}

fn psg_edges<F>(node: PassiveNode&) {
    for i in node.edges.len / 8 {
        let spline = binary::u32le(node.edges, i * 8 + 4) as! i32;
        F(PassiveEdge { binary::u32le(node.edges, i * 8), spline });
    }
}
