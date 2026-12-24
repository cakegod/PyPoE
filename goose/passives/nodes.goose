import std;

fn index_passive_nodes(raw: u8[:], tree: game::PassiveTree&, requested: u32[>..]&) -> bool {
    var warnings = str("");
    fn group(id: i64, data: formats::PassiveGroup) {}
    let _, error = formats::visit_passive_graph(raw, warnings, group) { g, n =>
        let duplicate = tree.ids.contains(n.skill); let node = tree.node(n.skill); requested.push(n.skill);
        formats::psg_edges(n) { e => tree.connect(node, e.target, duplicate); };
    };
    if error.len != 0 || warnings.len != 0 { return false; }
    tree.complete();
    return true;
}
