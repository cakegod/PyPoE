namespace lint;
import std;
import .syntax;
import .facts_shared;

fn assignment_op_len(p: Program&, off: i64) -> i64 {
    if off < 0 || off >= p.source.len { return 0; }
    let c0 = p.source[off];
    let c1: u8 = if off + 1 < p.source.len { p.source[off + 1] } else { 0 };
    if c0 == '=' { return if c1 == '=' { 0 } else { 1 }; }
    if c0 == '.' && c1 == '=' { return 2; }
    if c0 == '+' || c0 == '-' || c0 == '*' || c0 == '/' || c0 == '%' || c0 == '&' || c0 == '|' || c0 == '^' {
        if c1 == '=' { return 2; }
    }
    if (c0 == '<' && c1 == '<') || (c0 == '>' && c1 == '>') {
        if off + 2 < p.source.len && p.source[off + 2] == '=' { return 3; }
    }
    return 0;
}

fn unwrap_name_binding(p: Program&, node: i64, depth: i64) -> i64 {
    var x = node;
    var steps = 0;
    while x >= 0 && x < p.nodes.len && steps < 16 && depth < 32 {
        steps++;
        let n = p.nodes[x];
        if n.kind == NK_PAREN { x = n.a; continue; }
        if n.kind == NK_UNARY && n.b >= 0 && n.b < p.source.len && p.source[n.b] == '&' {
            x = n.a;
            continue;
        }
        break;
    }
    if x >= 0 && x < p.nodes.len && p.nodes[x].kind == NK_NAME { return p.nodes[x].binding; }
    return -1;
}

// Slice-likeness for mutation marking must be decided without evaluating any
// expression: this runs before the fact caches exist, and evaluating an
// initializer here would cache a root before all mutation marks are applied.
fn type_kind_is_open(k: i64) -> bool {
    return k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC;
}

fn type_descriptor_slice_like(p: Program&, tid: i64, depth: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len || depth > 24 { return false; }
    let k = p.t_kind[tid];
    if k == TK_SLICE { return true; }
    if k == TK_REF {
        let e = p.t_elem[tid];
        if e < 0 || e >= p.t_kind.len { return true; }
        let ek = p.t_kind[e];
        return ek == TK_SLICE || type_kind_is_open(ek);
    }
    return type_kind_is_open(k);
}

recursive fn node_is_slice_like(p: Program&, node: i64, depth: i64) -> bool {
    if node < 0 || node >= p.nodes.len || depth > 24 { return true; }
    let n = p.nodes[node];
    if n.kind == NK_NAME {
        if n.binding >= 0 { return binding_is_slice_like(p, n.binding, depth + 1); }
        return true;
    }
    if n.kind == NK_PAREN { return node_is_slice_like(p, n.a, depth + 1); }
    if n.kind == NK_UNARY {
        let off = n.b;
        if off >= 0 && off < p.source.len && p.source[off] == '&' {
            return node_is_slice_like(p, n.a, depth + 1);
        }
        return false;
    }
    if n.kind == NK_SLICE || n.kind == NK_STRING { return true; }
    if n.kind == NK_CAST {
        if n.type_id >= 0 { return type_descriptor_slice_like(p, n.type_id, depth + 1); }
        return true;
    }
    if n.kind == NK_ARRAY || n.kind == NK_ARRAY_REP || n.kind == NK_STRUCT_LIT
        || n.kind == NK_INT || n.kind == NK_FLOAT || n.kind == NK_CHAR
        || n.kind == NK_BOOL || n.kind == NK_NULL || n.kind == NK_SELF
        || n.kind == NK_UNKNOWN || n.kind == NK_BINARY || n.kind == NK_RANGE { return false; }
    // Index, member and call results depend on types not evaluated here.
    // Treat them as slice-like conservatively; marking only turns roots into
    // unknown, it never enables a rewrite.
    return true;
}

// -1 means the binding has no annotation type; 0 and 1 are the descriptor answer.
fn binding_descriptor_slice_like(p: Program&, bi: i64, depth: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len || depth > 24 { return 0; }
    let b = p.bindings[bi];
    if b.type_id < 0 { return -1; }
    return if type_descriptor_slice_like(p, b.type_id, depth + 1) { 1 } else { 0 };
}

recursive fn binding_is_slice_like(p: Program&, bi: i64, depth: i64) -> bool {
    if bi < 0 || bi >= p.bindings.len || depth > 24 { return false; }
    let b = p.bindings[bi];
    let d = binding_descriptor_slice_like(p, bi, depth + 1);
    if d >= 0 { return d == 1; }
    if b.kind == BK_FIELD { return false; }
    if b.kind == BK_LET || b.kind == BK_VAR || b.kind == BK_CONST {
        let init = binding_init_node(p, bi);
        if init >= 0 { return node_is_slice_like(p, init, depth + 1); }
    }
    return false;
}

fn type_is_ref_to_slice(p: Program&, tid: i64, depth: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len || depth > 24 { return false; }
    return p.t_kind[tid] == TK_REF && type_descriptor_slice_like(p, tid, depth + 1);
}

recursive fn mark_binding_mutated(p: Program&, bi: i64, depth: i64) {
    if bi < 0 || bi >= p.bindings.len || depth > 32 { return; }
    if p.b_mut[bi] != 0 { return; }
    p.b_mut[bi] = 1;
    let b = p.bindings[bi];
    if b.kind == BK_FIELD { return; }
    // A reference-to-slice binding points at a slice slot: a write through it
    // can change the slot's root, even when the reference itself is not
    // reassigned. This stays syntax/descriptor-only; no expression evaluation.
    let init = binding_init_node(p, bi);
    if init < 0 { return; }
    var propagate = false;
    if b.type_id >= 0 {
        propagate = type_is_ref_to_slice(p, b.type_id, depth + 1);
    } else if b.kind == BK_LET || b.kind == BK_VAR || b.kind == BK_CONST {
        // An untyped binding may name a reference to a slice; propagate
        // conservatively to a slice-like source binding.
        propagate = true;
    }
    if propagate {
        let sbi = unwrap_name_binding(p, init, 0);
        if sbi >= 0 && sbi != bi && binding_is_slice_like(p, sbi, depth + 1) {
            mark_binding_mutated(p, sbi, depth + 1);
        }
    }
}

fn member_is_readonly_call(p: Program&, member: i64) -> bool {
    if member < 0 || member >= p.nodes.len { return false; }
    let n = p.nodes[member];
    if n.kind != NK_MEMBER || n.b < 0 || n.c <= n.b || n.c > p.source.len { return false; }
    let w = p.source[n.b..n.c];
    return w == "len" || w == "to_bytes" || w == "bytes_of";
}

// A slice-like name whose slot can be reached by reference (explicit or
// implicit reference, aggregate element, return) may be mutated through a
// path the linter does not follow. Reading the slice value itself (iterable,
// member, index, slice base) does not expose its slot.
fn slice_name_escapes(p: Program&, ni: i64) -> bool {
    if ni < 0 || ni >= p.nodes.len { return false; }
    let bi = p.nodes[ni].binding;
    if bi < 0 || !binding_is_slice_like(p, bi, 0) { return false; }
    var x = ni;
    var steps = 0;
    while steps < 64 {
        let par = p.nodes[x].parent;
        if par < 0 || par >= p.nodes.len { return false; }
        let pn = p.nodes[par];
        if pn.kind == NK_PAREN { x = par; steps++; continue; }
        if pn.kind == NK_MEMBER && pn.a == x { return false; }
        if pn.kind == NK_INDEX && pn.a == x { return false; }
        if pn.kind == NK_SLICE && pn.a == x { return false; }
        if pn.kind == NK_FOR && pn.b == x { return false; }
        if pn.kind == NK_UNARY { return true; }
        if pn.kind == NK_LET || pn.kind == NK_BINARY || pn.kind == NK_ARRAY
            || pn.kind == NK_ARRAY_REP || pn.kind == NK_STRUCT_LIT || pn.kind == NK_CALL
            || pn.kind == NK_RETURN { return true; }
        x = par;
        steps++;
    }
    return true;
}

// Mark slice-like bindings whose slot can change: direct assignment, a call
// argument, or a mutating member call on the slice receiver. The fact layer
// then answers an unknown root instead of keeping the initializer root.
fn mark_mutations(p: Program&) {
    for ni in 0..p.nodes.len {
        if p.nodes[ni].kind == NK_NAME && slice_name_escapes(p, ni) {
            let bi = p.nodes[ni].binding;
            if bi >= 0 { mark_binding_mutated(p, bi, 0); }
        }
    }
    for ni in 0..p.nodes.len {
        let n = p.nodes[ni];
        if n.kind == NK_BINARY && assignment_op_len(p, n.c) > 0 {
            let lhs = n.a;
            var x = lhs;
            var steps = 0;
            while x >= 0 && x < p.nodes.len && steps < 16 && p.nodes[x].kind == NK_PAREN {
                x = p.nodes[x].a;
                steps++;
            }
            if x >= 0 && x < p.nodes.len && p.nodes[x].kind == NK_NAME && p.nodes[x].binding >= 0 {
                mark_binding_mutated(p, p.nodes[x].binding, 0);
            }
        }
    }
    for ni in 0..p.nodes.len {
        let n = p.nodes[ni];
        if n.kind != NK_CALL { continue; }
        let callee = n.a;
        var c = n.first;
        while c >= 0 && c < p.nodes.len {
            let nx = p.nodes[c].next;
            if c != callee && p.nodes[c].kind != NK_BLOCK {
                let bi = unwrap_name_binding(p, c, 0);
                if bi >= 0 && binding_is_slice_like(p, bi, 0) {
                    mark_binding_mutated(p, bi, 0);
                }
            }
            c = nx;
        }
        if callee >= 0 && callee < p.nodes.len && p.nodes[callee].kind == NK_MEMBER && !member_is_readonly_call(p, callee) {
            let bi = unwrap_name_binding(p, p.nodes[callee].a, 0);
            if bi >= 0 && binding_is_slice_like(p, bi, 0) {
                mark_binding_mutated(p, bi, 0);
            }
        }
    }
}
