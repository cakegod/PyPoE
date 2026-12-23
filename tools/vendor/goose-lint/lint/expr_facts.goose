namespace lint;
import std;
import .lexer;
import .syntax;
import .literals;
import .facts_shared;
import .parser;
import .type_parse;
import .type_resolve;
import .type_layout;
import .roots;
import .mutation;

let BOP_UNKNOWN = 0;
let BOP_EQ = 1;
let BOP_ORDER = 2;
let BOP_LOGIC = 3;
let BOP_SHIFT = 4;
let BOP_ARITH = 5;
let BOP_BITWISE = 6;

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
        let sk = type_kind_or_unknown(p, sub);
        if sk == TK_ARRAY {
            let ak = p.t_akind[sub];
            fill_shape(p, node, ak, p.t_cap[sub], if plain { mask_of_akind(ak) } else { 0 }, p.t_elem[sub]);
        } else if sk == TK_SLICE {
            fill_shape(p, node, AK_SLICE, CAP_UNKNOWN, if plain { BR_SLICE } else { 0 }, p.t_elem[sub]);
        } else if type_is_inline_storage(p, sub) {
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

fn type_kind_or_unknown(p: Program&, tid: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return TK_UNKNOWN; }
    return p.t_kind[tid];
}

fn type_is_integer_kind(k: i64) -> bool {
    return k == TK_I8 || k == TK_I16 || k == TK_I32 || k == TK_I64
        || k == TK_U8 || k == TK_U16 || k == TK_U32 || k == TK_U64;
}

fn type_is_numeric_kind(k: i64) -> bool {
    return type_is_integer_kind(k) || k == TK_F32 || k == TK_F64;
}

// Inline storage belongs to the containing value; references, slices, callables
// and unresolved types point elsewhere or are not known.
fn type_is_inline_storage(p: Program&, tid: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len { return false; }
    let k = p.t_kind[tid];
    if k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC || k == TK_REF || k == TK_SLICE || k == TK_FN { return false; }
    return true;
}

fn same_primitive_type(p: Program&, ta: i64, tb: i64) -> bool {
    if ta < 0 || tb < 0 || ta >= p.t_kind.len || tb >= p.t_kind.len { return false; }
    let ka = p.t_kind[ta];
    if ka != p.t_kind[tb] { return false; }
    if ka != TK_BOOL && !type_is_numeric_kind(ka) { return false; }
    return type_equal(p, ta, tb, 0) == FV_YES;
}

fn binary_op_kind(p: Program&, off: i64) -> i64 {
    if off < 0 || off >= p.source.len { return BOP_UNKNOWN; }
    let c0 = p.source[off];
    let c1: u8 = if off + 1 < p.source.len { p.source[off + 1] } else { 0 };
    let c2: u8 = if off + 2 < p.source.len { p.source[off + 2] } else { 0 };
    if c0 == '=' && c1 == '=' { return BOP_EQ; }
    if c0 == '!' && c1 == '=' { return BOP_EQ; }
    if c0 == '<' || c0 == '>' {
        if c1 == '=' { return BOP_ORDER; }
        if c1 == c0 {
            if c2 == '=' { return BOP_UNKNOWN; }
            return BOP_SHIFT;
        }
        return BOP_ORDER;
    }
    if c0 == '&' {
        if c1 == '&' { return BOP_LOGIC; }
        if c1 == '=' { return BOP_UNKNOWN; }
        return BOP_BITWISE;
    }
    if c0 == '|' {
        if c1 == '|' { return BOP_LOGIC; }
        if c1 == '=' { return BOP_UNKNOWN; }
        return BOP_BITWISE;
    }
    if c0 == '^' {
        if c1 == '=' { return BOP_UNKNOWN; }
        return BOP_BITWISE;
    }
    if c0 == '+' || c0 == '-' || c0 == '*' {
        if c1 == '=' { return BOP_UNKNOWN; }
        return BOP_ARITH;
    }
    // `/`, `%` and their assignments can trap or reject constant division by
    // zero; keep them unknown instead of guessing a result type.
    return BOP_UNKNOWN;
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

fn unwrap_parens(p: Program&, node: i64) -> i64 {
    var x = node;
    var steps = 0;
    while x >= 0 && x < p.nodes.len && steps < 16 && p.nodes[x].kind == NK_PAREN {
        x = p.nodes[x].a;
        steps++;
    }
    return x;
}

fn literal_operand(p: Program&, node: i64) -> i64 {
    let x = unwrap_parens(p, node);
    if x >= 0 && x < p.nodes.len && p.nodes[x].kind == NK_INT { return x; }
    return -1;
}

// Classify the left operand of a shift as the compiler does:
// -1 unknown/rejected, 0 non-constant (result has the left operand's type),
// 1 constant i64 (nonnegative/signed, result i64), 2 constant u64 (result u64).
recursive fn const_left_kind(p: Program&, node: i64, depth: i64) -> i64 {
    if depth > 32 { return -1; }
    let x = unwrap_parens(p, node);
    if x < 0 || x >= p.nodes.len { return -1; }
    let n = p.nodes[x];
    if n.kind == NK_INT {
        let info = decode_literal(node_text(p, x));
        if !info.syntax || !info.fits { return -1; }
        if info.kind == TK_U64 { return 2; }
        if info.kind == TK_I64 { return 1; }
        return -1;
    }
    if n.kind == NK_UNARY {
        var opc: u8 = 0;
        if n.b >= 0 && n.b < p.source.len { opc = p.source[n.b]; }
        if opc == '~' {
            let c = const_left_kind(p, n.a, depth + 1);
            if c == 1 || c == 2 { return 1; }
            if c == 0 { return 0; }
            return -1;
        }
        if opc == '-' {
            let c = const_left_kind(p, n.a, depth + 1);
            if c == 1 { return 1; }
            if c == 2 {
                let lit = literal_operand(p, n.a);
                if lit >= 0 {
                    let info = decode_literal(node_text(p, lit));
                    if info.syntax && info.fits && info.mag == 9223372036854775808 { return 1; }
                }
                return -1;
            }
            if c == 0 { return 0; }
            return -1;
        }
        return -1;
    }
    if n.kind == NK_NAME || n.kind == NK_INDEX || n.kind == NK_MEMBER || n.kind == NK_CALL
        || n.kind == NK_CAST || n.kind == NK_SLICE || n.kind == NK_ARRAY || n.kind == NK_ARRAY_REP
        || n.kind == NK_STRUCT_LIT || n.kind == NK_FLOAT || n.kind == NK_BOOL
        || n.kind == NK_STRING || n.kind == NK_CHAR || n.kind == NK_NULL || n.kind == NK_SELF {
        return 0;
    }
    return -1;
}

fn shift_result_type(p: Program&, left: i64, lt: i64, rt: i64, depth: i64) -> i64 {
    if lt < 0 || lt >= p.t_kind.len || rt < 0 || rt >= p.t_kind.len { return -1; }
    if !type_is_integer_kind(p.t_kind[lt]) || !type_is_integer_kind(p.t_kind[rt]) { return -1; }
    let c = const_left_kind(p, left, depth + 1);
    if c == 1 { return prim_type(p, TK_I64); }
    if c == 2 { return prim_type(p, TK_U64); }
    if c == 0 { return lt; }
    return -1;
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
        let info = decode_literal(node_text(p, node));
        if info.kind < 0 {
            set_expr_facts(p, node, -1, FV_UNKNOWN, -1);
            return -1;
        }
        let t = prim_type(p, info.kind);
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
            var t: i64 = -1;
            if t0 >= 0 && t0 < p.t_kind.len {
                let k0 = p.t_kind[t0];
                if k0 == TK_BOOL || (k0 == TK_REF && (p.t_flags[t0] & TF_OPTIONAL) != 0) {
                    t = prim_type(p, TK_BOOL);
                }
            }
            set_expr_facts(p, node, t, FV_NO, -1);
            return t;
        }
        if opc == '~' {
            var t: i64 = -1;
            if t0 >= 0 && t0 < p.t_kind.len && type_is_integer_kind(p.t_kind[t0]) { t = t0; }
            set_expr_facts(p, node, t, FV_NO, -1);
            return t;
        }
        if opc == '-' {
            var t: i64 = -1;
            if t0 >= 0 && t0 < p.t_kind.len {
                let k0 = p.t_kind[t0];
                let lit = literal_operand(p, c);
                if lit >= 0 {
                    // NumericUnary's constant rule: a signed literal negates
                    // to i64; an unsigned literal is accepted only at exactly
                    // 2^63 (i64.min) and is rejected above that.
                    let info = decode_literal(node_text(p, lit));
                    if info.syntax && info.fits {
                        if info.kind == TK_I64 { t = prim_type(p, TK_I64); }
                        else if info.kind == TK_U64 && info.mag == 9223372036854775808 { t = prim_type(p, TK_I64); }
                    }
                } else if k0 == TK_I8 || k0 == TK_I16 || k0 == TK_I32 || k0 == TK_I64
                    || k0 == TK_F32 || k0 == TK_F64 {
                    t = t0;
                }
                // Unsigned, bool, slice, struct and enum non-literals are
                // either rejected by the compiler or outside the copied rule.
            }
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
        let op = binary_op_kind(p, n.c);
        var t: i64 = -1;
        if op == BOP_EQ {
            if same_primitive_type(p, ta, tb) { t = prim_type(p, TK_BOOL); }
        } else if op == BOP_ORDER {
            if same_primitive_type(p, ta, tb) && type_is_numeric_kind(p.t_kind[ta]) {
                t = prim_type(p, TK_BOOL);
            }
        } else if op == BOP_LOGIC {
            if type_kind_or_unknown(p, ta) == TK_BOOL && type_kind_or_unknown(p, tb) == TK_BOOL {
                t = prim_type(p, TK_BOOL);
            }
        } else if op == BOP_SHIFT {
            t = shift_result_type(p, a, ta, tb, depth);
        } else if op == BOP_ARITH {
            if same_primitive_type(p, ta, tb) && type_is_numeric_kind(p.t_kind[ta]) { t = ta; }
        } else if op == BOP_BITWISE {
            if same_primitive_type(p, ta, tb) && type_is_integer_kind(p.t_kind[ta]) { t = ta; }
        }
        set_expr_facts(p, node, t, FV_NO, -1);
        return t;
    }
    if kind == NK_CAST {
        var c = n.first;
        var steps = 0;
        var source_t: i64 = -1;
        while c >= 0 && steps < 64 {
            steps++;
            let nx = p.nodes[c].next;
            source_t = eval_node(p, c, depth + 1);
            c = nx;
        }
        let tid = n.type_id;
        var out: i64 = -1;
        if tid >= 0 && tid < p.t_kind.len && type_known(p, tid) && source_t >= 0 && source_t < p.t_kind.len {
            let tk = p.t_kind[tid];
            let sk = p.t_kind[source_t];
            if tk != TK_VARINT && type_is_numeric_kind(tk) && type_is_numeric_kind(sk) {
                out = tid;
            }
        }
        set_expr_facts(p, node, out, FV_NO, -1);
        return out;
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
            let has_inline_elem = type_is_inline_storage(p, elem) && type_is_fixed_class(p, elem) == FV_YES;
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
                let info = decode_literal(node_text(p, cnt));
                if info.kind == TK_I64 { cap = info.mag as i64; }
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
        // An array literal is homogeneous; the first element fixes its type
        // and later plain integer literals adapt to it when they fit, as in
        // the compiler's ArrayLit::Check (mixed or unknown leaves it unknown).
        var all_same = true;
        var cc = n.first;
        var csteps = 0;
        while cc >= 0 && cc < p.nodes.len && csteps < 2048 {
            csteps++;
            let ci = cc;
            cc = p.nodes[ci].next;
            if p.f_type[ci] >= 0 && type_equal(p, et, p.f_type[ci], 0) == FV_YES { continue; }
            if !int_literal_adapts_to(p, ci, et) { all_same = false; }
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
                    // Inline fields (arrays, structs, enums, scalars) belong to
                    // the base's storage. A reference or slice field points at
                    // storage reached through the loaded value, so its root is
                    // unknown here.
                    if type_is_inline_storage(p, ft) {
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

// Single owner of fact preparation after syntax parsing/name resolution:
// initializes the fact arrays, resolves all annotation types, and marks
// mutations. Expression facts stay demand-driven in eval_node. All facts live
// in flat parallel arrays keyed by node or binding id; no second tree is built.
fn prepare_facts(p: Program&) {
    init_fact_arrays(p);
    resolve_all_types(p);
    mark_mutations(p);
}

fn parse_source(p: Program&) {
    parse_program(p);
    resolve_names(p);
}
