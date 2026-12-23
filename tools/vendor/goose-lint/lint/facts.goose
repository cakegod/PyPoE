namespace lint;
import std;
import .lexer;
import .syntax;
import .types;
import .parser;

fn resolve_names(p: Program&) {
    // Bind every value identifier to its nearest visible declaration. Member
    // fields stay member names, so custom methods cannot be confused with
    // builtins by name.
    for i in 0..p.nodes.len {
        let n = p.nodes[i];
        if n.kind != NK_NAME { continue; }
        p.nodes[i].binding = find_binding_for(p, n.start, n.end, n.scope, n.start);
    }
}

fn init_fact_arrays(p: Program&) {
    p.f_type.clear(); p.f_elem.clear(); p.f_akind.clear(); p.f_cap.clear(); p.f_mask.clear();
    p.f_writable.clear(); p.f_elem_linear.clear(); p.f_elem_relref.clear();
    p.f_root.clear(); p.f_bce.clear(); p.f_done.clear();
    for i in 0..p.nodes.len {
        p.f_type.push(-1);
        p.f_elem.push(-1);
        p.f_akind.push(AK_UNKNOWN);
        p.f_cap.push(CAP_UNKNOWN);
        p.f_mask.push(0);
        p.f_writable.push(FV_UNKNOWN);
        p.f_elem_linear.push(FV_UNKNOWN);
        p.f_elem_relref.push(FV_UNKNOWN);
        p.f_root.push(-1);
        p.f_bce.push(BCE_UNKNOWN);
        p.f_done.push(0);
    }
    p.b_type.clear(); p.b_root.clear(); p.b_mut.clear();
    for i in 0..p.bindings.len {
        p.b_type.push(-2);
        p.b_root.push(-2);
        p.b_mut.push(0);
    }
    p.r_base.clear(); p.r_parent.clear(); p.r_field.clear(); p.r_kind.clear(); p.r_scope.clear();
}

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

fn const_index_field(p: Program&, idx: i64) -> i64 {
    if idx < 0 || idx >= p.nodes.len { return 0; }
    if p.nodes[idx].kind != NK_INT { return 0; }
    let v = decode_uint_text(node_text(p, idx));
    if v < 0 || v > 1000000000 { return 0; }
    return -3 - v;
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
fn type_descriptor_slice_like(p: Program&, tid: i64, depth: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len || depth > 24 { return false; }
    let k = p.t_kind[tid];
    if k == TK_SLICE { return true; }
    if k == TK_REF {
        let e = p.t_elem[tid];
        if e < 0 || e >= p.t_kind.len { return true; }
        let ek = p.t_kind[e];
        if ek == TK_SLICE { return true; }
        if ek == TK_UNKNOWN || ek == TK_NAMED || ek == TK_GENERIC { return true; }
        return false;
    }
    if k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC { return true; }
    return false;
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

recursive fn binding_is_slice_like(p: Program&, bi: i64, depth: i64) -> bool {
    if bi < 0 || bi >= p.bindings.len || depth > 24 { return false; }
    let b = p.bindings[bi];
    if b.kind == BK_FIELD {
        if b.type_id >= 0 { return type_descriptor_slice_like(p, b.type_id, depth + 1); }
        return false;
    }
    if b.type_id >= 0 { return type_descriptor_slice_like(p, b.type_id, depth + 1); }
    if b.kind == BK_LET || b.kind == BK_VAR || b.kind == BK_CONST {
        let init = binding_init_node(p, bi);
        if init >= 0 { return node_is_slice_like(p, init, depth + 1); }
    }
    return false;
}

fn type_is_ref_to_slice(p: Program&, tid: i64, depth: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len || depth > 24 { return false; }
    if p.t_kind[tid] != TK_REF { return false; }
    let e = p.t_elem[tid];
    if e < 0 || e >= p.t_kind.len { return true; }
    let ek = p.t_kind[e];
    return ek == TK_SLICE || ek == TK_UNKNOWN || ek == TK_NAMED || ek == TK_GENERIC;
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

fn root_add(p: Program&, base: i64, parent: i64, field: i64, kind: i64, scope: i64) -> i64 {
    let idx = p.r_base.len;
    p.r_base.push(base);
    p.r_parent.push(parent);
    p.r_field.push(field);
    p.r_kind.push(kind);
    p.r_scope.push(scope);
    return idx;
}

fn root_same_path(p: Program&, a: i64, b: i64) -> bool {
    if a < 0 || b < 0 || a >= p.r_base.len || b >= p.r_base.len { return false; }
    var x = a;
    var y = b;
    var steps = 0;
    while steps < 128 {
        steps++;
        if x == y { return true; }
        if x < 0 || y < 0 { return false; }
        if p.r_base[x] != p.r_base[y] || p.r_kind[x] != p.r_kind[y] { return false; }
        let px = p.r_parent[x];
        let py = p.r_parent[y];
        if px < 0 && py < 0 { return true; }
        if px < 0 || py < 0 { return false; }
        if p.r_field[x] != p.r_field[y] { return false; }
        x = px;
        y = py;
    }
    return false;
}

fn root_is_prefix(p: Program&, short_root: i64, long_root: i64) -> bool {
    if short_root < 0 || long_root < 0 { return false; }
    var x = long_root;
    var steps = 0;
    while x >= 0 && steps < 128 {
        if root_same_path(p, short_root, x) { return true; }
        x = p.r_parent[x];
        steps++;
    }
    return false;
}

fn root_canonical(p: Program&, r: i64) -> i64 {
    var x = r;
    var steps = 0;
    while x >= 0 && x < p.r_base.len && steps < 128 {
        if p.r_kind[x] == RK_CAPTURED && p.r_field[x] < 0 && p.r_parent[x] >= 0 {
            x = p.r_parent[x];
            steps++;
            continue;
        }
        break;
    }
    return x;
}

fn roots_alias(p: Program&, a: i64, b: i64) -> i64 {
    if a < 0 || b < 0 || a >= p.r_base.len || b >= p.r_base.len { return ALIAS_UNKNOWN; }
    let ca = root_canonical(p, a);
    let cb = root_canonical(p, b);
    if ca < 0 || cb < 0 || ca >= p.r_base.len || cb >= p.r_base.len { return ALIAS_UNKNOWN; }
    if root_same_path(p, ca, cb) { return ALIAS_MAYBE; }
    let ka = p.r_kind[ca];
    let kb = p.r_kind[cb];
    if ka == RK_CALL || kb == RK_CALL { return ALIAS_UNKNOWN; }
    if ka == RK_TEMP || kb == RK_TEMP { return ALIAS_NO; }
    if p.r_base[ca] == p.r_base[cb] && ka == kb {
        if root_is_prefix(p, ca, cb) || root_is_prefix(p, cb, ca) { return ALIAS_MAYBE; }
        return ALIAS_NO;
    }
    if ka == RK_PARAM || kb == RK_PARAM {
        if ka == RK_PARAM && kb == RK_PARAM { return ALIAS_MAYBE; }
        let proot = if ka == RK_PARAM { ca } else { cb };
        let oroot = if ka == RK_PARAM { cb } else { ca };
        let other = p.r_kind[oroot];
        if other == RK_LOCAL {
            // A parameter of a nested function or lambda can receive an
            // enclosing function's local, whose captured root canonicalises
            // back to that local. Only a local of the same function is
            // provably distinct from the parameter.
            let sp = scope_fn(p, p.r_scope[proot]);
            let so = scope_fn(p, p.r_scope[oroot]);
            if sp < 0 || so < 0 || sp != so { return ALIAS_MAYBE; }
            return ALIAS_NO;
        }
        if other == RK_GLOBAL || other == RK_CAPTURED { return ALIAS_MAYBE; }
        return ALIAS_NO;
    }
    return ALIAS_NO;
}

fn scope_fn(p: Program&, scope: i64) -> i64 {
    var s = scope;
    var steps = 0;
    while s >= 0 && s < p.scopes.len && steps < 128 {
        if p.scopes[s].kind == SK_FN || p.scopes[s].kind == SK_LAMBDA { return s; }
        s = p.scopes[s].parent;
        steps++;
    }
    return -1;
}

fn binding_root_kind(p: Program&, bi: i64, use_scope: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return RK_UNKNOWN; }
    let b = p.bindings[bi];
    let bfn = scope_fn(p, b.scope);
    let ufn = scope_fn(p, use_scope);
    if b.kind == BK_FIELD { return RK_UNKNOWN; }
    if b.kind == BK_PARAM || b.kind == BK_LAMBDA {
        if bfn >= 0 && ufn >= 0 && bfn != ufn { return RK_CAPTURED; }
        return RK_PARAM;
    }
    if b.kind == BK_LET || b.kind == BK_VAR || b.kind == BK_CONST || b.kind == BK_LOOP {
        if bfn < 0 { return RK_GLOBAL; }
        if ufn >= 0 && bfn != ufn { return RK_CAPTURED; }
        return RK_LOCAL;
    }
    return RK_UNKNOWN;
}

fn binding_init_node(p: Program&, bi: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let b = p.bindings[bi];
    if b.decl < 0 || b.decl >= p.nodes.len { return -1; }
    let d = p.nodes[b.decl];
    if d.kind == NK_LET && d.c >= 0 && d.c < p.nodes.len { return d.c; }
    if d.kind == NK_FIELD && d.a >= 0 && d.a < p.nodes.len { return d.a; }
    return -1;
}

fn fill_shape(p: Program&, node: i64, ak: i64, cap: i64, mask: i64, elem: i64) {
    p.f_akind[node] = ak;
    p.f_cap[node] = cap;
    p.f_mask[node] = mask;
    p.f_elem[node] = elem;
    if elem >= 0 && elem < p.t_kind.len {
        p.f_elem_linear[node] = type_has_linear(p, elem, 0);
        p.f_elem_relref[node] = type_has_relref(p, elem, 0);
    } else {
        p.f_elem_linear[node] = FV_UNKNOWN;
        p.f_elem_relref[node] = FV_UNKNOWN;
    }
}

fn set_expr_facts(p: Program&, node: i64, tid: i64, writable: i64, root: i64) {
    p.f_type[node] = tid;
    p.f_writable[node] = writable;
    p.f_root[node] = root;
    p.f_bce[node] = BCE_UNKNOWN;
    if tid < 0 || tid >= p.t_kind.len {
        fill_shape(p, node, AK_UNKNOWN, CAP_UNKNOWN, 0, -1);
        return;
    }
    let k = p.t_kind[tid];
    let flags = p.t_flags[tid];
    if k == TK_REF {
        let sub = p.t_elem[tid];
        let plain = (flags & TF_OPTIONAL) == 0 && p.t_lenstore[tid] == 0;
        if sub >= 0 && sub < p.t_kind.len && p.t_kind[sub] == TK_ARRAY {
            let ak = p.t_akind[sub];
            fill_shape(p, node, ak, p.t_cap[sub], if plain { mask_of_akind(ak) } else { 0 }, p.t_elem[sub]);
        } else if sub >= 0 && sub < p.t_kind.len && p.t_kind[sub] == TK_SLICE {
            fill_shape(p, node, AK_SLICE, CAP_UNKNOWN, if plain { BR_SLICE } else { 0 }, p.t_elem[sub]);
        } else if sub >= 0 && sub < p.t_kind.len && p.t_kind[sub] != TK_UNKNOWN && p.t_kind[sub] != TK_NAMED {
            fill_shape(p, node, AK_NONE, CAP_UNKNOWN, 0, sub);
        } else {
            fill_shape(p, node, AK_UNKNOWN, CAP_UNKNOWN, 0, -1);
        }
        return;
    }
    if k == TK_ARRAY {
        let ak = p.t_akind[tid];
        fill_shape(p, node, ak, p.t_cap[tid], mask_of_akind(ak), p.t_elem[tid]);
        return;
    }
    if k == TK_SLICE {
        fill_shape(p, node, AK_SLICE, CAP_UNKNOWN, BR_SLICE, p.t_elem[tid]);
        return;
    }
    if k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC {
        fill_shape(p, node, AK_UNKNOWN, CAP_UNKNOWN, 0, -1);
        return;
    }
    fill_shape(p, node, AK_NONE, CAP_UNKNOWN, 0, -1);
}

fn prim_type(p: Program&, kind: i64) -> i64 {
    return add_type(p, kind);
}

fn temp_root_for(p: Program&, node: i64, scope: i64) -> i64 {
    return root_add(p, -(node + 2), -1, -1, RK_TEMP, scope);
}

fn call_root_for(p: Program&, node: i64, scope: i64) -> i64 {
    return root_add(p, -(node + 2), -1, -1, RK_CALL, scope);
}

fn unwrap_iter_ref(p: Program&, tid: i64) -> i64 {
    var t = tid;
    var steps = 0;
    while t >= 0 && t < p.t_kind.len && steps < 8 {
        steps++;
        if p.t_kind[t] != TK_REF { break; }
        if (p.t_flags[t] & TF_OPTIONAL) != 0 { break; }
        t = p.t_elem[t];
    }
    return t;
}

fn unwrap_member_type(p: Program&, tid: i64) -> i64 {
    var t = tid;
    var steps = 0;
    while t >= 0 && t < p.t_kind.len && steps < 8 {
        steps++;
        if p.t_kind[t] != TK_REF { break; }
        if (p.t_flags[t] & TF_OPTIONAL) != 0 { return -1; }
        t = p.t_elem[t];
    }
    return t;
}

recursive fn loop_binding_type(p: Program&, bi: i64, depth: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let b = p.bindings[bi];
    if b.kind != BK_LOOP { return -1; }
    let pat = b.decl;
    if pat < 0 || pat >= p.nodes.len { return -1; }
    if p.nodes[pat].kind != NK_PAT_NAME { return -1; }
    let loop_node = p.nodes[pat].parent;
    if loop_node < 0 || loop_node >= p.nodes.len || p.nodes[loop_node].kind != NK_FOR { return -1; }
    let iter = p.nodes[loop_node].b;
    if iter < 0 || iter >= p.nodes.len { return -1; }
    if p.nodes[iter].kind == NK_RANGE { return -1; }
    let it = eval_node(p, iter, depth + 1);
    let t = unwrap_iter_ref(p, it);
    if t < 0 || t >= p.t_kind.len { return -1; }
    let k = p.t_kind[t];
    if k != TK_ARRAY && k != TK_SLICE { return -1; }
    let elem = p.t_elem[t];
    if elem < 0 || elem >= p.t_kind.len { return -1; }
    if type_is_fixed_class(p, elem) != FV_YES { return -1; }
    return load_type(p, elem);
}

recursive fn binding_type(p: Program&, bi: i64, depth: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let cached = p.b_type[bi];
    if cached != -2 {
        if cached == -3 { return -1; }
        return cached;
    }
    if depth > 96 { return -1; }
    p.b_type[bi] = -3;
    let b = p.bindings[bi];
    let tid0: i64 = if b.type_id >= 0 { b.type_id } else { -1 };
    var tid: i64 = tid0;
    if tid < 0 {
        if b.kind == BK_LET || b.kind == BK_VAR || b.kind == BK_CONST {
            let init = binding_init_node(p, bi);
            if init >= 0 {
                let it = eval_node(p, init, depth + 1);
                if b.byref == 1 {
                    if it >= 0 {
                        let rt = add_type(p, TK_REF);
                        p.t_elem[rt] = it;
                        p.t_lenstore[rt] = 0;
                        p.t_flags[rt] = 0;
                        tid = rt;
                    } else { tid = -1; }
                } else { tid = it; }
            }
        } else if b.kind == BK_LOOP {
            tid = loop_binding_type(p, bi, depth + 1);
        }
    }
    p.b_type[bi] = tid;
    return tid;
}

fn type_known(p: Program&, tid: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len { return false; }
    let k = p.t_kind[tid];
    return k != TK_UNKNOWN && k != TK_GENERIC && k != TK_NAMED;
}

recursive fn binding_writable(p: Program&, bi: i64, use_scope: i64, depth: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return FV_UNKNOWN; }
    let b = p.bindings[bi];
    let tid = binding_type(p, bi, depth + 1);
    if b.kind == BK_CONST { return FV_NO; }
    if tid >= 0 && tid < p.t_kind.len && (p.t_flags[tid] & TF_CONST) != 0 { return FV_NO; }
    if b.kind == BK_FIELD { return if b.field_const != 0 { FV_NO } else { FV_YES }; }
    if b.kind == BK_LOOP { return FV_UNKNOWN; }
    if b.kind == BK_PARAM {
        if !type_known(p, tid) { return FV_UNKNOWN; }
        return FV_YES;
    }
    if b.kind == BK_LAMBDA { return FV_UNKNOWN; }
    var inherit = false;
    if b.byref == 1 { inherit = true; }
    else if type_known(p, tid) && (p.t_kind[tid] == TK_REF || p.t_kind[tid] == TK_SLICE) { inherit = true; }
    if inherit {
        let init = binding_init_node(p, bi);
        if init >= 0 {
            eval_node(p, init, depth + 1);
            return p.f_writable[init];
        }
        return FV_UNKNOWN;
    }
    if b.kind == BK_LET || b.kind == BK_VAR {
        if !type_known(p, tid) { return FV_UNKNOWN; }
        return FV_YES;
    }
    return FV_UNKNOWN;
}

recursive fn binding_root(p: Program&, bi: i64, use_scope: i64, depth: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let rk = binding_root_kind(p, bi, use_scope);
    if rk == RK_UNKNOWN { return -1; }
    if rk != RK_CAPTURED {
        let cached = p.b_root[bi];
        if cached != -2 {
            if cached == -3 { return -1; }
            return cached;
        }
        p.b_root[bi] = -3;
    }
    let b = p.bindings[bi];
    let tid = binding_type(p, bi, depth + 1);
    // A reference to a slice names a slice slot whose target array can be
    // rebound; its loaded root is not stable, so keep it unknown.
    if tid >= 0 && tid < p.t_kind.len && p.t_kind[tid] == TK_REF {
        let re = p.t_elem[tid];
        if re >= 0 && re < p.t_kind.len && p.t_kind[re] == TK_SLICE {
            if rk == RK_CAPTURED { return -1; }
            p.b_root[bi] = -1;
            return -1;
        }
    }
    if p.b_mut[bi] != 0 && tid >= 0 && tid < p.t_kind.len {
        let mk = p.t_kind[tid];
        if mk == TK_SLICE || mk == TK_REF || mk == TK_ARRAY {
            if rk == RK_CAPTURED { return -1; }
            p.b_root[bi] = -1;
            return -1;
        }
    }
    let init = binding_init_node(p, bi);
    var init_root: i64 = -1;
    if init >= 0 {
        eval_node(p, init, depth + 1);
        init_root = p.f_root[init];
    }
    var root: i64 = -1;
    let home_kind = binding_root_kind(p, bi, b.scope);
    let fresh_kind = if home_kind == RK_UNKNOWN || home_kind == RK_CAPTURED { rk } else { home_kind };
    let fresh = root_add(p, bi + 1, -1, -1, fresh_kind, b.scope);
    if b.kind == BK_LOOP {
        if tid >= 0 && tid < p.t_kind.len {
            let k = p.t_kind[tid];
            if (k == TK_SLICE || k == TK_REF) { root = -1; }
            else if type_is_fixed_class(p, tid) == FV_YES { root = fresh; }
            else { root = -1; }
        }
    } else if init < 0 {
        if b.byref != 0 { root = -1; } else { root = fresh; }
    } else if b.byref == 1 {
        root = init_root;
    } else {
        let tk: i64 = if tid >= 0 && tid < p.t_kind.len { p.t_kind[tid] } else { TK_UNKNOWN };
        if tk == TK_SLICE || tk == TK_REF {
            root = init_root;
        } else if tk == TK_ARRAY {
            let ak = p.t_akind[tid];
            let ik = p.nodes[init].kind;
            if ak == AK_FIXED || ik == NK_ARRAY || ik == NK_ARRAY_REP {
                root = fresh;
            } else {
                root = init_root;
            }
        } else if tk == TK_UNKNOWN || tk == TK_GENERIC || tk == TK_NAMED {
            if init_root >= 0 && init_root < p.r_base.len && p.r_kind[init_root] == RK_CALL {
                root = init_root;
            } else {
                root = -1;
            }
        } else if tk == TK_STRUCT || tk == TK_ENUM || type_is_fixed_class(p, tid) == FV_YES {
            root = fresh;
        } else {
            root = init_root;
        }
    }
    if rk == RK_CAPTURED {
        if root >= 0 { return root_add(p, bi + 1, root, -1, RK_CAPTURED, b.scope); }
        return -1;
    }
    p.b_root[bi] = root;
    return root;
}

recursive fn eval_node(p: Program&, node: i64, depth: i64) -> i64 {
    if node < 0 || node >= p.nodes.len { return -1; }
    if p.f_done[node] == 1 { return p.f_type[node]; }
    p.f_done[node] = 1;
    if depth > 160 { return -1; }
    let n = p.nodes[node];
    let kind = n.kind;
    if kind == NK_NAME {
        let bi = n.binding;
        if bi >= 0 && bi < p.bindings.len {
            let b = p.bindings[bi];
            if b.kind == BK_STRUCT {
                let t = add_type(p, TK_STRUCT);
                p.t_decl[t] = bi;
                set_expr_facts(p, node, t, FV_NO, -1);
                return t;
            }
            if b.kind == BK_ENUM {
                let t = add_type(p, TK_ENUM);
                p.t_decl[t] = bi;
                set_expr_facts(p, node, t, FV_NO, -1);
                return t;
            }
            if b.kind == BK_FN || b.kind == BK_TYPE {
                set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
                return -1;
            }
            let raw_tid = binding_type(p, bi, depth + 1);
            let tid = load_type(p, raw_tid);
            let wr = binding_writable(p, bi, n.scope, depth + 1);
            let root = binding_root(p, bi, n.scope, depth + 1);
            set_expr_facts(p, node, tid, wr, root);
            return tid;
        }
        set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
        return -1;
    }
    if kind == NK_INT {
        let txt = node_text(p, node);
        let k = if ends_with(txt, "u") || ends_with(txt, "u64") { TK_U64 } else { TK_I64 };
        let t = prim_type(p, k);
        set_expr_facts(p, node, t, FV_NO, -1);
        return t;
    }
    if kind == NK_FLOAT {
        let t = prim_type(p, TK_F64);
        set_expr_facts(p, node, t, FV_NO, -1);
        return t;
    }
    if kind == NK_CHAR {
        let t = prim_type(p, TK_I64);
        set_expr_facts(p, node, t, FV_NO, -1);
        return t;
    }
    if kind == NK_BOOL {
        let t = prim_type(p, TK_BOOL);
        set_expr_facts(p, node, t, FV_NO, -1);
        return t;
    }
    if kind == NK_STRING {
        let e = prim_type(p, TK_U8);
        let t = add_type(p, TK_SLICE);
        p.t_elem[t] = e;
        p.t_flags[t] = TF_CONST;
        let root = temp_root_for(p, node, n.scope);
        set_expr_facts(p, node, t, FV_NO, root);
        return t;
    }
    if kind == NK_NULL || kind == NK_SELF || kind == NK_UNKNOWN {
        set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
        return -1;
    }
    if kind == NK_PAREN {
        let c = n.a;
        let t = eval_node(p, c, depth + 1);
        let wr = if c >= 0 && c < p.nodes.len { p.f_writable[c] } else { FV_UNKNOWN };
        let root = if c >= 0 && c < p.nodes.len { p.f_root[c] } else { -1 };
        set_expr_facts(p, node, t, wr, root);
        return t;
    }
    if kind == NK_UNARY {
        let c = n.a;
        let t0 = eval_node(p, c, depth + 1);
        let off = n.b;
        var is_inc = false;
        var opc: u8 = 0;
        if off >= 0 && off + 1 < p.source.len {
            if (p.source[off] == '+' && p.source[off + 1] == '+') || (p.source[off] == '-' && p.source[off + 1] == '-') { is_inc = true; }
        }
        if !is_inc && off >= 0 && off < p.source.len { opc = p.source[off]; }
        if is_inc {
            set_expr_facts(p, node, -1, FV_NO, -1);
            return -1;
        }
        if opc == '&' {
            let wr = if c >= 0 && c < p.nodes.len { p.f_writable[c] } else { FV_UNKNOWN };
            let root = if c >= 0 && c < p.nodes.len { p.f_root[c] } else { -1 };
            // No references to references: & of a reference location yields
            // the stored reference, loaded.
            if t0 >= 0 && t0 < p.t_kind.len && p.t_kind[t0] == TK_REF {
                set_expr_facts(p, node, t0, wr, root);
                return t0;
            }
            if t0 < 0 || t0 >= p.t_kind.len || wr == FV_UNKNOWN {
                set_expr_facts(p, node, -1, FV_UNKNOWN, root);
                return -1;
            }
            let pt = plain_of(p, t0);
            let rt = add_type(p, TK_REF);
            p.t_elem[rt] = pt;
            p.t_lenstore[rt] = 0;
            p.t_flags[rt] = if wr == FV_NO { TF_CONST } else { 0 };
            set_expr_facts(p, node, rt, wr, root);
            return rt;
        }
        if opc == '!' {
            let t = prim_type(p, TK_BOOL);
            set_expr_facts(p, node, t, FV_NO, -1);
            return t;
        }
        if opc == '-' || opc == '~' {
            let t = if t0 >= 0 && t0 < p.t_kind.len { t0 } else { -1 };
            set_expr_facts(p, node, t, FV_NO, -1);
            return t;
        }
        set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
        return -1;
    }
    if kind == NK_BINARY {
        let a = n.a;
        let bnode = n.b;
        let ta = eval_node(p, a, depth + 1);
        let tb = eval_node(p, bnode, depth + 1);
        let off = n.c;
        var cls = 0;
        if off >= 0 && off < p.source.len {
            let c0 = p.source[off];
            var c1: u8 = 0;
            if off + 1 < p.source.len { c1 = p.source[off + 1]; }
            if c0 == '=' { cls = if c1 == '=' { 1 } else { 2 }; }
            else if c0 == '!' { if c1 == '=' { cls = 1; } }
            else if c0 == '<' || c0 == '>' {
                if c1 == c0 { cls = 3; }
                else if c0 == '>' && c1 == '>' { cls = 3; }
                else { cls = 1; }
            }
            else if c0 == '&' { if c1 == '&' { cls = 1; } else if c1 == '=' { cls = 2; } else { cls = 3; } }
            else if c0 == '|' { if c1 == '|' { cls = 1; } else if c1 == '=' { cls = 2; } else { cls = 3; } }
            else if c0 == '+' || c0 == '-' || c0 == '*' || c0 == '/' || c0 == '%' || c0 == '^' {
                cls = if c1 == '=' { 2 } else { 3 };
            }
        }
        if cls == 1 {
            let t = prim_type(p, TK_BOOL);
            set_expr_facts(p, node, t, FV_NO, -1);
            return t;
        }
        if cls == 3 && ta >= 0 && tb >= 0 && type_equal(p, ta, tb, 0) == FV_YES {
            set_expr_facts(p, node, ta, FV_NO, -1);
            return ta;
        }
        set_expr_facts(p, node, -1, FV_NO, -1);
        return -1;
    }
    if kind == NK_CAST {
        var c = n.first;
        var steps = 0;
        while c >= 0 && steps < 64 {
            steps++;
            let nx = p.nodes[c].next;
            eval_node(p, c, depth + 1);
            c = nx;
        }
        let tid = n.type_id;
        set_expr_facts(p, node, tid, FV_NO, -1);
        return tid;
    }
    if kind == NK_INDEX {
        let base = n.a;
        let idx = n.b;
        let bt = eval_node(p, base, depth + 1);
        if idx >= 0 { eval_node(p, idx, depth + 1); }
        let t = unwrap_member_type(p, bt);
        if t >= 0 && t < p.t_kind.len && (p.t_kind[t] == TK_ARRAY || p.t_kind[t] == TK_SLICE) {
            let elem = p.t_elem[t];
            let rt = load_type(p, elem);
            var wr = FV_UNKNOWN;
            if base >= 0 && base < p.nodes.len {
                let bw = p.f_writable[base];
                if bw == FV_NO { wr = FV_NO; }
                else if elem >= 0 && elem < p.t_kind.len && (p.t_flags[elem] & TF_CONST) != 0 { wr = FV_NO; }
                else { wr = bw; }
            }
            // Inline elements live inside the base array. Reference and slice
            // elements point elsewhere, and a dynamic index does not name one
            // element, so their roots stay unknown.
            var root: i64 = -1;
            let ek = if elem >= 0 && elem < p.t_kind.len { p.t_kind[elem] } else { TK_UNKNOWN };
            let has_inline_elem = ek != TK_UNKNOWN && ek != TK_NAMED && ek != TK_GENERIC
                && ek != TK_REF && ek != TK_SLICE && ek != TK_FN && type_is_fixed_class(p, elem) == FV_YES;
            // Only an array starts at its root; a slice view can start at an
            // offset, so its element path is not known without the view base.
            if has_inline_elem && p.t_kind[t] == TK_ARRAY {
                let key = const_index_field(p, idx);
                let br = if base >= 0 && base < p.nodes.len { p.f_root[base] } else { -1 };
                let cr = root_canonical(p, br);
                if key != 0 && cr >= 0 && cr < p.r_base.len {
                    root = root_add(p, p.r_base[cr], cr, key, p.r_kind[cr], p.r_scope[cr]);
                }
            }
            set_expr_facts(p, node, rt, wr, root);
            return rt;
        }
        set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
        return -1;
    }
    if kind == NK_SLICE {
        let base = n.a;
        let lo = n.b;
        let hi = n.c;
        let bt = eval_node(p, base, depth + 1);
        if lo >= 0 { eval_node(p, lo, depth + 1); }
        if hi >= 0 { eval_node(p, hi, depth + 1); }
        let t0 = unwrap_member_type(p, bt);
        let root = if base >= 0 && base < p.nodes.len { p.f_root[base] } else { -1 };
        if t0 >= 0 && t0 < p.t_kind.len && (p.t_kind[t0] == TK_ARRAY || p.t_kind[t0] == TK_SLICE) {
            let elem = p.t_elem[t0];
            let bw = if base >= 0 && base < p.nodes.len { p.f_writable[base] } else { FV_UNKNOWN };
            if bw == FV_UNKNOWN {
                p.f_type[node] = -1;
                p.f_writable[node] = FV_UNKNOWN;
                p.f_root[node] = root;
                p.f_bce[node] = BCE_UNKNOWN;
                fill_shape(p, node, AK_SLICE, CAP_UNKNOWN, BR_SLICE, elem);
                return -1;
            }
            let st = add_type(p, TK_SLICE);
            p.t_elem[st] = elem;
            p.t_flags[st] = if bw == FV_NO { TF_CONST } else { 0 };
            set_expr_facts(p, node, st, bw, root);
            return st;
        }
        set_expr_facts(p, node, -1, FV_UNKNOWN, root);
        return -1;
    }
    if kind == NK_ARRAY || kind == NK_ARRAY_REP {
        var c = n.first;
        var steps = 0;
        var count = 0;
        while c >= 0 && steps < 2048 {
            steps++;
            let nx = p.nodes[c].next;
            eval_node(p, c, depth + 1);
            count++;
            c = nx;
        }
        let root = temp_root_for(p, node, n.scope);
        if kind == NK_ARRAY_REP {
            let fill = n.a;
            let cnt = n.b;
            let et = if fill >= 0 && fill < p.nodes.len { p.f_type[fill] } else { -1 };
            if et < 0 || et >= p.t_kind.len {
                set_expr_facts(p, node, -1, FV_NO, root);
                return -1;
            }
            let fixed = type_is_fixed_class(p, et);
            if fixed == FV_UNKNOWN {
                set_expr_facts(p, node, -1, FV_NO, root);
                return -1;
            }
            var cap = CAP_UNKNOWN;
            if cnt >= 0 && cnt < p.nodes.len && p.nodes[cnt].kind == NK_INT {
                let v = decode_uint_text(node_text(p, cnt));
                if v >= 0 { cap = v; }
            }
            let at = add_array_type(p, et, if fixed == FV_YES { AK_FIXED } else { AK_VAR }, cap, 0, 0);
            if fixed != FV_YES { p.t_lenstore[at] = 4; }
            set_expr_facts(p, node, at, FV_NO, root);
            return at;
        }
        if n.a < 0 {
            if count == 0 {
                set_expr_facts(p, node, -1, FV_NO, root);
                return -1;
            }
            set_expr_facts(p, node, -1, FV_UNKNOWN, root);
            return -1;
        }
        let first = n.a;
        let et = if first >= 0 && first < p.nodes.len { p.f_type[first] } else { -1 };
        if et < 0 || et >= p.t_kind.len {
            set_expr_facts(p, node, -1, FV_NO, root);
            return -1;
        }
        // An array literal is homogeneous; mixed or unknown elements leave
        // the literal type unknown instead of taking the first element.
        var all_same = true;
        var cc = n.first;
        var csteps = 0;
        while cc >= 0 && cc < p.nodes.len && csteps < 2048 {
            csteps++;
            let ci = cc;
            cc = p.nodes[ci].next;
            if p.f_type[ci] < 0 || type_equal(p, et, p.f_type[ci], 0) != FV_YES { all_same = false; }
        }
        if !all_same {
            set_expr_facts(p, node, -1, FV_UNKNOWN, root);
            return -1;
        }
        let fixed = type_is_fixed_class(p, et);
        if fixed == FV_UNKNOWN {
            set_expr_facts(p, node, -1, FV_NO, root);
            return -1;
        }
        var count_elems = count;
        if kind == NK_ARRAY && n.a >= 0 {
            var cc = p.nodes[node].first;
            count_elems = 0;
            var s2 = 0;
            while cc >= 0 && s2 < 2048 { count_elems++; cc = p.nodes[cc].next; s2++; }
        }
        let at = add_array_type(p, et, if fixed == FV_YES { AK_FIXED } else { AK_VAR }, if fixed == FV_YES { count_elems } else { CAP_UNKNOWN }, if fixed == FV_YES { 0 } else { 4 }, 0);
        set_expr_facts(p, node, at, FV_NO, root);
        return at;
    }
    if kind == NK_STRUCT_LIT {
        let base = n.a;
        eval_node(p, base, depth + 1);
        var c = n.first;
        var steps = 0;
        while c >= 0 && steps < 2048 {
            steps++;
            let nx = p.nodes[c].next;
            if c != base { eval_node(p, c, depth + 1); }
            c = nx;
        }
        var tid: i64 = -1;
        if base >= 0 && base < p.nodes.len && p.nodes[base].kind == NK_NAME {
            let bi = p.nodes[base].binding;
            if bi >= 0 && bi < p.bindings.len && p.bindings[bi].kind == BK_STRUCT {
                let st = add_type(p, TK_STRUCT);
                p.t_decl[st] = bi;
                tid = st;
            }
        }
        let root = temp_root_for(p, node, n.scope);
        set_expr_facts(p, node, tid, FV_NO, root);
        return tid;
    }
    if kind == NK_CALL {
        var c = n.first;
        var steps = 0;
        while c >= 0 && steps < 2048 {
            steps++;
            let nx = p.nodes[c].next;
            eval_node(p, c, depth + 1);
            c = nx;
        }
        let root = call_root_for(p, node, n.scope);
        set_expr_facts(p, node, -1, FV_UNKNOWN, root);
        return -1;
    }
    if kind == NK_MEMBER {
        let base = n.a;
        let bt = eval_node(p, base, depth + 1);
        if n.b < 0 || n.c <= n.b || n.c > p.source.len {
            set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
            return -1;
        }
        let fname = p.source[n.b..n.c];
        let base_ak = if base >= 0 && base < p.nodes.len { p.f_akind[base] } else { AK_UNKNOWN };
        let base_mask = if base >= 0 && base < p.nodes.len { p.f_mask[base] } else { 0 };
        if fname == "len" && base_mask != 0 {
            let t = prim_type(p, TK_I64);
            set_expr_facts(p, node, t, FV_NO, -1);
            return t;
        }
        if fname == "push" || fname == "append" || fname == "pop" || fname == "clear" || fname == "resize" {
            set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
            return -1;
        }
        let st = unwrap_member_type(p, bt);
        if st >= 0 && st < p.t_kind.len && p.t_kind[st] == TK_STRUCT {
            let decl = p.t_decl[st];
            let fbi = struct_find_field(p, decl, n.b, n.c);
            if fbi >= 0 {
                let ft = struct_field_type(p, fbi);
                let ftval = load_type(p, ft);
                let fb = p.bindings[fbi];
                var root: i64 = -1;
                let base_root = if base >= 0 && base < p.nodes.len { p.f_root[base] } else { -1 };
                let ext_root = root_canonical(p, base_root);
                if ext_root >= 0 && ext_root < p.r_base.len && ft >= 0 && ft < p.t_kind.len {
                    let ftk = p.t_kind[ft];
                    // Inline fields (arrays, structs, enums, scalars) belong to
                    // the base's storage. A reference or slice field points at
                    // storage reached through the loaded value, so its root is
                    // unknown here.
                    if ftk != TK_REF && ftk != TK_SLICE && ftk != TK_UNKNOWN && ftk != TK_NAMED && ftk != TK_GENERIC && ftk != TK_FN {
                        root = root_add(p, p.r_base[ext_root], ext_root, fbi, p.r_kind[ext_root], p.r_scope[ext_root]);
                    }
                }
                let bw = if base >= 0 && base < p.nodes.len { p.f_writable[base] } else { FV_UNKNOWN };
                var wr = FV_UNKNOWN;
                if fb.field_const != 0 { wr = FV_NO; }
                else if ft >= 0 && ft < p.t_kind.len && (p.t_flags[ft] & TF_CONST) != 0 { wr = FV_NO; }
                else { wr = bw; }
                set_expr_facts(p, node, ftval, wr, root);
                return ftval;
            }
        }
        set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
        return -1;
    }
    if kind == NK_RANGE {
        eval_node(p, n.a, depth + 1);
        eval_node(p, n.b, depth + 1);
        set_expr_facts(p, node, -1, FV_NO, -1);
        return -1;
    }
    set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
    return -1;
}

// One shared fact build after syntax parsing/name resolution. All facts live in
// flat parallel arrays keyed by node or binding id; no second tree is built.
fn prepare_facts(p: Program&) {
    init_fact_arrays(p);
    resolve_all_types(p);
    mark_mutations(p);
}

fn parse_source(p: Program&) {
    parse_program(p);
    resolve_names(p);
}
