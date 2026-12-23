namespace lint;
import std;
import .syntax;
import .type_parse;
import .type_layout;
import .expr_facts;

fn const_index_field(p: Program&, idx: i64) -> i64 {
    if idx < 0 || idx >= p.nodes.len { return 0; }
    if p.nodes[idx].kind != NK_INT { return 0; }
    let v = decode_uint_text(node_text(p, idx));
    if v < 0 || v > 1000000000 { return 0; }
    return -3 - v;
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

fn temp_root_for(p: Program&, node: i64, scope: i64) -> i64 {
    return root_add(p, -(node + 2), -1, -1, RK_TEMP, scope);
}

fn call_root_for(p: Program&, node: i64, scope: i64) -> i64 {
    return root_add(p, -(node + 2), -1, -1, RK_CALL, scope);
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
            if ak == AK_FIXED || ik == NK_ARRAY || ik == NK_ARRAY_REP || (ak == AK_LIMITED && type_is_fixed_class(p, tid) == FV_YES) {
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
