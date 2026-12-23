namespace lint;
import std;
import .syntax;
import .type_parse;

fn type_find_binding(p: Program&, name_start: i64, name_end: i64, scope: i64, use: i64) -> i64 {
    if name_start < 0 || name_end <= name_start { return -1; }
    let name = p.source[name_start..name_end];
    var s = scope;
    var steps = 0;
    while s >= 0 && steps < 128 {
        var best = -1;
        for b, bi in p.bindings {
            if b.scope != s { continue; }
            if b.kind != BK_STRUCT && b.kind != BK_ENUM && b.kind != BK_TYPE { continue; }
            let bn = p.source[b.name_start..b.name_end];
            if bn != name { continue; }
            if b.vis <= use || best < 0 { best = bi; }
        }
        if best >= 0 { return best; }
        s = p.scopes[s].parent;
        steps++;
    }
    return -1;
}

// Resolve every named annotation through local declarations. Cross-file,
// qualified and unknown names stay TK_UNKNOWN; nothing is guessed from text.
recursive fn resolve_type(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return -1; }
    if depth > 48 { p.t_kind[tid] = TK_UNKNOWN; p.t_flags[tid] = p.t_flags[tid] & ~TF_RESOLVING; return tid; }
    let kind = p.t_kind[tid];
    if kind == TK_NAMED {
        if (p.t_flags[tid] & TF_RESOLVING) != 0 { p.t_kind[tid] = TK_UNKNOWN; p.t_flags[tid] = p.t_flags[tid] & ~TF_RESOLVING; return tid; }
        p.t_flags[tid] = p.t_flags[tid] | TF_RESOLVING;
        let bi = type_find_binding(p, p.t_name_start[tid], p.t_name_end[tid], p.t_scope[tid], p.t_use[tid]);
        if bi < 0 { p.t_kind[tid] = TK_UNKNOWN; p.t_flags[tid] = p.t_flags[tid] & ~TF_RESOLVING; return tid; }
        let b = p.bindings[bi];
        if b.kind == BK_TYPE {
            if b.type_id < 0 {
                p.t_kind[tid] = TK_GENERIC;
                p.t_decl[tid] = bi;
            } else if b.type_id == tid || b.type_id < 0 || b.type_id >= p.t_kind.len {
                p.t_kind[tid] = TK_UNKNOWN;
            } else {
                resolve_type(p, b.type_id, depth + 1);
                if p.t_kind[b.type_id] == TK_NAMED {
                    p.t_kind[tid] = TK_UNKNOWN;
                } else {
                    let keep = p.t_flags[tid] & (TF_CONST | TF_LINEAR | TF_ENUM_VAR);
                    type_copy(p, tid, b.type_id, keep);
                }
            }
        } else if b.kind == BK_STRUCT {
            p.t_kind[tid] = TK_STRUCT;
            p.t_decl[tid] = bi;
        } else if b.kind == BK_ENUM {
            p.t_kind[tid] = TK_ENUM;
            p.t_decl[tid] = bi;
        } else {
            p.t_kind[tid] = TK_UNKNOWN;
        }
        p.t_flags[tid] = p.t_flags[tid] & ~TF_RESOLVING;
    }
    let k = p.t_kind[tid];
    if k == TK_ARRAY || k == TK_SLICE || k == TK_REF {
        let e = p.t_elem[tid];
        if e >= 0 { p.t_elem[tid] = resolve_type(p, e, depth + 1); }
        if k == TK_REF && (p.t_flags[tid] & TF_INPOOL) != 0 {
            let pb = find_binding_for(p, p.t_pool_start[tid], p.t_pool_end[tid], p.t_scope[tid], p.t_use[tid]);
            if pb >= 0 { p.t_decl[tid] = pb; }
        }
    } else if k == TK_STRUCT || k == TK_ENUM || k == TK_GENERIC {
        let astart = p.t_args_start[tid];
        let al = p.t_args_len[tid];
        if astart >= 0 && al > 0 {
            for j in 0..al {
                if astart + j < p.t_args.len {
                    p.t_args[astart + j] = resolve_type(p, p.t_args[astart + j], depth + 1);
                }
            }
        }
    }
    return tid;
}

fn resolve_all_types(p: Program&) {
    let n = p.t_kind.len;
    for i in 0..n { resolve_type(p, i, 0); }
}

fn struct_decl_node(p: Program&, bi: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let d = p.bindings[bi].decl;
    if d < 0 || d >= p.nodes.len { return -1; }
    if p.nodes[d].kind != NK_STRUCT { return -1; }
    return d;
}

fn field_name_is(p: Program&, bi: i64, name_start: i64, name_end: i64) -> bool {
    if bi < 0 || bi >= p.bindings.len { return false; }
    let b = p.bindings[bi];
    if b.name_end <= b.name_start { return false; }
    if name_end <= name_start { return false; }
    return p.source[b.name_start..b.name_end] == p.source[name_start..name_end];
}

fn struct_find_field(p: Program&, struct_binding: i64, name_start: i64, name_end: i64) -> i64 {
    let node = struct_decl_node(p, struct_binding);
    if node < 0 { return -1; }
    var c = p.nodes[node].first;
    var steps = 0;
    while c >= 0 && steps < 2048 {
        steps++;
        let n = p.nodes[c];
        if n.kind == NK_FIELD && n.binding >= 0 && field_name_is(p, n.binding, name_start, name_end) {
            return n.binding;
        }
        c = n.next;
    }
    return -1;
}

fn struct_field_type(p: Program&, field_binding: i64) -> i64 {
    if field_binding < 0 || field_binding >= p.bindings.len { return -1; }
    return p.bindings[field_binding].type_id;
}

fn enum_decl_node(p: Program&, bi: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let d = p.bindings[bi].decl;
    if d < 0 || d >= p.nodes.len { return -1; }
    if p.nodes[d].kind != NK_ENUM { return -1; }
    return d;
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
