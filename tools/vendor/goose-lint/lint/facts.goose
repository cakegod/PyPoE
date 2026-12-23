namespace lint;
import std;
import .lexer;
import .syntax;
import .types;
import .parser;

fn first_type_word(p: Program&, type_start: i64) -> const u8[:] {
    for t in p.tokens {
        if t.start < type_start { continue; }
        let w = p.source[t.start..t.end];
        if w == "const" || w == "linear" { continue; }
        if letter(w[0]) { return w; }
        return "";
    }
    return "";
}

fn find_alias_resolved(p: Program&, scope: i64, name: const u8[:], type_start: i64) -> i64 {
    var best = -1;
    var steps = 0;
    var s = scope;
    while s >= 0 && steps < 128 {
        for a in p.aliases {
            if a.scope == s && p.source[a.name_start..a.name_end] == name && a.type_start != type_start {
                best = a.resolved;
            }
        }
        if best >= 0 { return best; }
        s = p.scopes[s].parent;
        steps++;
    }
    return -1;
}

fn resolve_aliases(p: Program&) {
    // Resolve named aliases by declaration, never by spelling heuristics.
    var pass = 0;
    while pass < 16 {
        var changed = false;
        for i in 0..p.aliases.len {
            let a = p.aliases[i];
            if a.resolved != TY_CUSTOM { continue; }
            let word = first_type_word(p, a.type_start);
            if word.len == 0 { continue; }
            let resolved = find_alias_resolved(p, a.scope, word, a.type_start);
            if resolved >= 0 && resolved != a.resolved {
                p.aliases[i].resolved = resolved;
                changed = true;
            }
        }
        if !changed { break; }
        pass++;
    }
    for i in 0..p.bindings.len {
        let b = p.bindings[i];
        if b.type_kind != TY_CUSTOM || b.type_start < 0 { continue; }
        let word = first_type_word(p, b.type_start);
        if word.len == 0 { continue; }
        let resolved = find_alias_resolved(p, b.scope, word, b.type_start);
        if resolved >= 0 { p.bindings[i].type_kind = resolved; }
    }
}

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
    p.f_writable.clear(); p.f_elem_linear.clear(); p.f_elem_relref.clear(); p.f_elem_bytes.clear();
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
        p.f_elem_bytes.push(FV_UNKNOWN);
        p.f_root.push(-1);
        p.f_bce.push(BCE_UNKNOWN);
        p.f_done.push(0);
    }
    p.b_type.clear(); p.b_root.clear();
    for i in 0..p.bindings.len {
        p.b_type.push(-2);
        p.b_root.push(-2);
    }
    p.r_base.clear(); p.r_parent.clear(); p.r_field.clear(); p.r_kind.clear(); p.r_scope.clear();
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
        let other = if ka == RK_PARAM { kb } else { ka };
        if other == RK_LOCAL { return ALIAS_NO; }
        if other == RK_GLOBAL || other == RK_CAPTURED { return ALIAS_MAYBE; }
        return ALIAS_NO;
    }
    return ALIAS_NO;
}

fn scope_fn(p: Program&, scope: i64) -> i64 {
    var s = scope;
    var steps = 0;
    while s >= 0 && s < p.scopes.len && steps < 128 {
        if p.scopes[s].kind == SK_FN { return s; }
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
        p.f_elem_bytes[node] = type_is_bytes(p, elem, 0);
    } else {
        p.f_elem_linear[node] = FV_UNKNOWN;
        p.f_elem_relref[node] = FV_UNKNOWN;
        p.f_elem_bytes[node] = FV_UNKNOWN;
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
            let tid = binding_type(p, bi, depth + 1);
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
            var rt: i64 = -1;
            if t0 >= 0 && t0 < p.t_kind.len {
                rt = add_type(p, TK_REF);
                p.t_elem[rt] = t0;
                p.t_lenstore[rt] = 0;
                p.t_flags[rt] = 0;
            }
            let wr = if c >= 0 && c < p.nodes.len { p.f_writable[c] } else { FV_UNKNOWN };
            let root = if c >= 0 && c < p.nodes.len { p.f_root[c] } else { -1 };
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
            let root = if base >= 0 && base < p.nodes.len { p.f_root[base] } else { -1 };
            set_expr_facts(p, node, rt, wr, root);
            return rt;
        }
        let root = if base >= 0 && base < p.nodes.len { p.f_root[base] } else { -1 };
        set_expr_facts(p, node, -1, FV_UNKNOWN, root);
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
                let fb = p.bindings[fbi];
                var root: i64 = -1;
                let base_root = if base >= 0 && base < p.nodes.len { p.f_root[base] } else { -1 };
                var ext_root = base_root;
                if ext_root >= 0 && ext_root < p.r_base.len && p.r_kind[ext_root] == RK_CAPTURED && p.r_field[ext_root] < 0 && p.r_parent[ext_root] >= 0 {
                    ext_root = p.r_parent[ext_root];
                }
                if ext_root >= 0 && ext_root < p.r_base.len && ft >= 0 && ft < p.t_kind.len {
                    let ftk = p.t_kind[ft];
                    if ftk == TK_ARRAY || ftk == TK_STRUCT {
                        root = root_add(p, p.r_base[ext_root], ext_root, fbi, p.r_kind[ext_root], p.r_scope[ext_root]);
                    }
                }
                let bw = if base >= 0 && base < p.nodes.len { p.f_writable[base] } else { FV_UNKNOWN };
                var wr = FV_UNKNOWN;
                if fb.field_const != 0 { wr = FV_NO; }
                else if ft >= 0 && ft < p.t_kind.len && (p.t_flags[ft] & TF_CONST) != 0 { wr = FV_NO; }
                else { wr = bw; }
                set_expr_facts(p, node, ft, wr, root);
                return ft;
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
fn resolve_facts(p: Program&) {
    init_fact_arrays(p);
    resolve_all_types(p);
    for i in 0..p.nodes.len { eval_node(p, i, 0); }
}

fn fact_type_size(p: Program&, node: i64) -> i64 {
    if node < 0 || node >= p.f_type.len { return CAP_UNKNOWN; }
    let t = p.f_type[node];
    if t < 0 { return CAP_UNKNOWN; }
    return type_size(p, t, 0);
}

fn fact_elem_size(p: Program&, node: i64) -> i64 {
    if node < 0 || node >= p.f_elem.len { return CAP_UNKNOWN; }
    let t = p.f_elem[node];
    if t < 0 { return CAP_UNKNOWN; }
    return type_size(p, t, 0);
}

fn fact_type_name(p: Program&, node: i64) -> const u8[:] {
    if node < 0 || node >= p.f_type.len { return ""; }
    let t = p.f_type[node];
    if t < 0 || t >= p.t_kind.len { return ""; }
    if p.t_kind[t] != TK_STRUCT && p.t_kind[t] != TK_ENUM { return ""; }
    let bi = p.t_decl[t];
    if bi < 0 || bi >= p.bindings.len { return ""; }
    let b = p.bindings[bi];
    return p.source[b.name_start..b.name_end];
}

fn fact_alias_nodes(p: Program&, a: i64, b: i64) -> i64 {
    if a < 0 || b < 0 || a >= p.f_root.len || b >= p.f_root.len { return ALIAS_UNKNOWN; }
    return roots_alias(p, p.f_root[a], p.f_root[b]);
}

fn parse_source(p: Program&) {
    parse_program(p);
    resolve_aliases(p);
    resolve_names(p);
}
