namespace lint;
import .syntax;

// Shared syntax-only helper imported by both mutation marking and expression
// evaluation. Keeping it in a leaf module avoids any import cycle.
fn binding_init_node(p: Program&, bi: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let b = p.bindings[bi];
    if b.decl < 0 || b.decl >= p.nodes.len { return -1; }
    let d = p.nodes[b.decl];
    if d.kind == NK_LET && d.c >= 0 && d.c < p.nodes.len { return d.c; }
    if d.kind == NK_FIELD && d.a >= 0 && d.a < p.nodes.len { return d.a; }
    return -1;
}
