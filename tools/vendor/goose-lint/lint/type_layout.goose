namespace lint;
import std;
import .syntax;
import .type_resolve;

fn pad_align_of(p: Program&, tid: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return 1; }
    let k = p.t_kind[tid];
    if k == TK_BOOL || k == TK_I8 || k == TK_U8 { return 1; }
    if k == TK_I16 || k == TK_U16 { return 2; }
    if k == TK_I32 || k == TK_U32 || k == TK_F32 { return 4; }
    if k == TK_I64 || k == TK_U64 || k == TK_F64 { return 8; }
    if k == TK_VARINT { return 1; }
    if k == TK_REF {
        let w = p.t_lenstore[tid];
        if w == 0 { return 8; }
        if w == 9 { return 1; }
        if w == 1 || w == 2 || w == 4 || w == 8 { return w; }
        return 0;
    }
    if k == TK_SLICE { return 8; }
    return 1;
}

recursive fn enum_payload_size(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len || depth > 32 { return CAP_UNKNOWN; }
    let node = enum_decl_node(p, p.t_decl[tid]);
    if node < 0 { return CAP_UNKNOWN; }
    if p.nodes[node].aux <= 0 { return 0; }
    var maxp: i64 = 0;
    var off:  i64 = 0;
    var group_known = true;
    var saw_group = false;
    var unknown = false;
    var c = p.nodes[node].first;
    var steps = 0;
    while c >= 0 && steps < 4096 {
        steps++;
        let n = p.nodes[c];
        if n.kind == NK_VARIANT {
            if saw_group {
                if !group_known { unknown = true; }
                else if off > maxp { maxp = off; }
            }
            saw_group = true;
            off = 0;
            group_known = true;
        } else if n.kind == NK_FIELD && saw_group {
            if n.binding < 0 {
                if n.aux >= 0 { off += n.aux; }
                else if n.aux == -1 {
                    var next_tid: i64 = -1;
                    var d = n.next;
                    var ds = 0;
                    while d >= 0 && ds < 2048 {
                        ds++;
                        let dn = p.nodes[d];
                        if dn.kind == NK_VARIANT { break; }
                        if dn.kind == NK_FIELD && dn.binding >= 0 {
                            next_tid = struct_field_type(p, dn.binding);
                            break;
                        }
                        d = dn.next;
                    }
                    let a = pad_align_of(p, next_tid);
                    if a <= 0 { group_known = false; }
                    else if a > 1 { off = ((off + a - 1) / a) * a; }
                }
            } else {
                let fs = type_size(p, struct_field_type(p, n.binding), depth + 1);
                if fs < 0 { group_known = false; }
                else if fs > 0 && off > 9223372036854775807 - fs { group_known = false; }
                else { off += fs; }
            }
        }
        c = n.next;
    }
    if saw_group {
        if !group_known { unknown = true; }
        else if off > maxp { maxp = off; }
    }
    if unknown { return CAP_UNKNOWN; }
    return maxp;
}

recursive fn type_resizable(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len || depth > 32 { return FV_UNKNOWN; }
    let k = p.t_kind[tid];
    if k == TK_ARRAY {
        let ak = p.t_akind[tid];
        if ak == AK_GROW || ak == AK_GROWSHRINK { return FV_YES; }
        if ak == AK_FIXED || ak == AK_VAR || ak == AK_LIMITED { return FV_NO; }
        return FV_UNKNOWN;
    }
    if k == TK_STRUCT {
        let node = struct_decl_node(p, p.t_decl[tid]);
        if node < 0 { return FV_UNKNOWN; }
        if p.nodes[node].aux == 1 { return FV_NO; }
        var rv = FV_NO;
        var c = p.nodes[node].first;
        var steps = 0;
        while c >= 0 && steps < 2048 {
            steps++;
            let n = p.nodes[c];
            if n.kind == NK_FIELD && n.binding >= 0 {
                let ft = struct_field_type(p, n.binding);
                let r = type_resizable(p, ft, depth + 1);
                if r == FV_YES { return FV_YES; }
                if r == FV_UNKNOWN { rv = FV_UNKNOWN; }
            }
            c = n.next;
        }
        return rv;
    }
    if k == TK_ENUM {
        let node = enum_decl_node(p, p.t_decl[tid]);
        if node < 0 { return FV_UNKNOWN; }
        if (p.t_flags[tid] & TF_ENUM_VAR) != 0 {
            var rv = FV_NO;
            var c = p.nodes[node].first;
            var steps = 0;
            while c >= 0 && steps < 2048 {
                steps++;
                let n = p.nodes[c];
                if n.kind == NK_FIELD && n.binding >= 0 {
                    let r = type_resizable(p, struct_field_type(p, n.binding), depth + 1);
                    if r == FV_YES { return FV_YES; }
                    if r == FV_UNKNOWN { rv = FV_UNKNOWN; }
                }
                c = n.next;
            }
            return rv;
        }
        return FV_NO;
    }
    if k == TK_GENERIC || k == TK_UNKNOWN || k == TK_NAMED { return FV_UNKNOWN; }
    return FV_NO;
}

recursive fn type_size(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return CAP_UNKNOWN; }
    if depth > 32 { return CAP_UNKNOWN; }
    if p.t_size[tid] != -2 { return p.t_size[tid]; }
    let k = p.t_kind[tid];
    var sz: i64 = CAP_UNKNOWN;
    if k == TK_BOOL || k == TK_I8 || k == TK_U8 { sz = 1; }
    else if k == TK_I16 || k == TK_U16 { sz = 2; }
    else if k == TK_I32 || k == TK_U32 || k == TK_F32 { sz = 4; }
    else if k == TK_I64 || k == TK_U64 || k == TK_F64 { sz = 8; }
    else if k == TK_SLICE { sz = 16; }
    else if k == TK_REF {
        let w = p.t_lenstore[tid];
        let sub = p.t_elem[tid];
        if w > 0 {
            if w == 1 || w == 2 || w == 4 || w == 8 { sz = w; }
        } else if w == 0 {
            let r = type_resizable(p, sub, depth + 1);
            if r == FV_YES { sz = 16; }
            else if r == FV_NO { sz = 8; }
        }
    } else if k == TK_ARRAY {
        let ak = p.t_akind[tid];
        let sub = p.t_elem[tid];
        if ak == AK_FIXED || ak == AK_LIMITED {
            let c = p.t_cap[tid];
            if ak == AK_LIMITED && c == CAP_DYNAMIC { sz = CAP_UNKNOWN; }
            else if c < 0 { sz = CAP_UNKNOWN; }
            else {
                let es = type_size(p, sub, depth + 1);
                if es < 0 { sz = CAP_UNKNOWN; }
                else if es > 0 && c > 9223372036854775807 / es { sz = CAP_UNKNOWN; }
                else {
                    let body = es * c;
                    if ak == AK_FIXED { sz = body; }
                    else {
                        let lsz = if c <= 255 { 1 } else if c <= 65535 { 2 } else if c <= 4294967295 { 4 } else { 8 };
                        if body > 9223372036854775807 - lsz { sz = CAP_UNKNOWN; } else { sz = lsz + body; }
                    }
                }
            }
        }
    } else if k == TK_STRUCT {
        let node = struct_decl_node(p, p.t_decl[tid]);
        if node < 0 { sz = CAP_UNKNOWN; }
        else if p.nodes[node].aux == 1 { sz = CAP_UNKNOWN; }
        else {
            var off: i64 = 0;
            var known = true;
            var c = p.nodes[node].first;
            var steps = 0;
            while c >= 0 && steps < 2048 {
                steps++;
                let n = p.nodes[c];
                if n.kind == NK_FIELD && n.binding < 0 {
                    if n.aux >= 0 { off += n.aux; }
                    else {
                        var next_tid: i64 = -1;
                        var d = n.next;
                        var ds = 0;
                        while d >= 0 && ds < 2048 {
                            ds++;
                            let dn = p.nodes[d];
                            if dn.kind == NK_FIELD && dn.binding >= 0 { next_tid = struct_field_type(p, dn.binding); break; }
                            d = dn.next;
                        }
                        let a = pad_align_of(p, next_tid);
                        if a <= 0 { known = false; }
                        else if a > 1 { off = ((off + a - 1) / a) * a; }
                    }
                } else if n.kind == NK_FIELD {
                    let es = type_size(p, struct_field_type(p, n.binding), depth + 1);
                    if es < 0 { known = false; }
                    else {
                        if es > 0 && off > 9223372036854775807 - es { known = false; }
                        else { off += es; }
                    }
                }
                c = n.next;
            }
            if known { sz = if off == 0 { 1 } else { off }; }
        }
    } else if k == TK_ENUM {
        let node = enum_decl_node(p, p.t_decl[tid]);
        if node >= 0 && (p.t_flags[tid] & TF_ENUM_VAR) == 0 {
            let maxp = enum_payload_size(p, tid, depth + 1);
            if maxp >= 0 {
                let ts = if p.nodes[node].aux <= 256 { 1 } else { 2 };
                if maxp > 9223372036854775807 - ts { sz = CAP_UNKNOWN; }
                else { sz = ts + maxp; }
            }
        }
    }
    p.t_size[tid] = sz;
    return sz;
}

recursive fn type_props(p: Program&, tid: i64, depth: i64) {
    if tid < 0 || tid >= p.t_kind.len { return; }
    if p.t_linear[tid] != -1 { return; }
    if depth > 32 { return; }
    let k = p.t_kind[tid];
    let flags = p.t_flags[tid];
    var lin = FV_NO;
    var rel = FV_NO;
    if k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC {
        lin = FV_UNKNOWN; rel = FV_UNKNOWN;
    } else if k == TK_ENUM {
        // Compiler HoldsLinearOf recurses into enum payload fields; a payload
        // holding a linear value is reported by typecheck (and rejected there).
        let node = enum_decl_node(p, p.t_decl[tid]);
        if node < 0 { lin = FV_UNKNOWN; rel = FV_UNKNOWN; }
        else {
            var lv = FV_NO;
            var rv = FV_NO;
            var c = p.nodes[node].first;
            var steps = 0;
            while c >= 0 && steps < 2048 {
                steps++;
                let n = p.nodes[c];
                if n.kind == NK_FIELD && n.binding >= 0 {
                    let ft = struct_field_type(p, n.binding);
                    type_props(p, ft, depth + 1);
                    var fl = FV_UNKNOWN;
                    var fr = FV_UNKNOWN;
                    if ft >= 0 && ft < p.t_kind.len {
                        fl = if p.t_linear[ft] < 0 { FV_UNKNOWN } else { p.t_linear[ft] };
                        fr = if p.t_relref[ft] < 0 { FV_UNKNOWN } else { p.t_relref[ft] };
                    }
                    if fl == FV_YES { lv = FV_YES; }
                    else if fl == FV_UNKNOWN && lv != FV_YES { lv = FV_UNKNOWN; }
                    if fr == FV_YES { rv = FV_YES; }
                    else if fr == FV_UNKNOWN && rv != FV_YES { rv = FV_UNKNOWN; }
                }
                c = n.next;
            }
            lin = lv; rel = rv;
        }
    } else if k == TK_STRUCT {
        let node = struct_decl_node(p, p.t_decl[tid]);
        if node < 0 { lin = FV_UNKNOWN; rel = FV_UNKNOWN; }
        else {
            var lv = FV_NO;
            var rv = FV_NO;
            var c = p.nodes[node].first;
            var steps = 0;
            while c >= 0 && steps < 2048 {
                steps++;
                let n = p.nodes[c];
                if n.kind == NK_FIELD && n.binding >= 0 {
                    let ft = struct_field_type(p, n.binding);
                    type_props(p, ft, depth + 1);
                    var fl = FV_UNKNOWN;
                    var fr = FV_UNKNOWN;
                    if ft >= 0 && ft < p.t_kind.len {
                        fl = if p.t_linear[ft] < 0 { FV_UNKNOWN } else { p.t_linear[ft] };
                        fr = if p.t_relref[ft] < 0 { FV_UNKNOWN } else { p.t_relref[ft] };
                    }
                    if fl == FV_YES { lv = FV_YES; }
                    else if fl == FV_UNKNOWN && lv != FV_YES { lv = FV_UNKNOWN; }
                    if fr == FV_YES { rv = FV_YES; }
                    else if fr == FV_UNKNOWN && rv != FV_YES { rv = FV_UNKNOWN; }
                }
                c = n.next;
            }
            lin = lv; rel = rv;
        }
    } else if k == TK_ARRAY {
        let e = p.t_elem[tid];
        type_props(p, e, depth + 1);
        if e >= 0 && e < p.t_kind.len {
            lin = if p.t_linear[e] < 0 { FV_UNKNOWN } else { p.t_linear[e] };
            rel = if p.t_relref[e] < 0 { FV_UNKNOWN } else { p.t_relref[e] };
        } else { lin = FV_UNKNOWN; rel = FV_UNKNOWN; }
    } else if k == TK_REF {
        let w = p.t_lenstore[tid];
        if w == 0 { rel = FV_NO; }
        else if w < 0 { rel = FV_UNKNOWN; }
        else if (flags & TF_INPOOL) != 0 { rel = FV_NO; }
        else { rel = FV_YES; }
    }
    if (flags & TF_LINEAR) != 0 { lin = FV_YES; }
    p.t_linear[tid] = lin;
    p.t_relref[tid] = rel;
}

fn type_has_linear(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return FV_UNKNOWN; }
    type_props(p, tid, depth);
    let v = p.t_linear[tid];
    if v < 0 { return FV_UNKNOWN; }
    return v;
}

fn type_has_relref(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return FV_UNKNOWN; }
    type_props(p, tid, depth);
    let v = p.t_relref[tid];
    if v < 0 { return FV_UNKNOWN; }
    return v;
}

fn mask_of_akind(ak: i64) -> i64 {
    if ak == AK_FIXED { return BR_FIXED; }
    if ak == AK_VAR { return BR_VAR; }
    if ak == AK_LIMITED { return BR_LIMITED; }
    if ak == AK_GROW { return BR_GROW; }
    if ak == AK_GROWSHRINK { return BR_GROWSHRINK; }
    if ak == AK_SLICE { return BR_SLICE; }
    return 0;
}

fn type_is_fixed_class(p: Program&, tid: i64) -> i64 {
    return type_is_fixed_class_depth(p, tid, 0);
}

recursive fn type_is_fixed_class_depth(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len || depth > 32 { return FV_UNKNOWN; }
    let k = p.t_kind[tid];
    if k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC { return FV_UNKNOWN; }
    if k == TK_VARINT { return FV_NO; }
    if k == TK_ENUM {
        let node = enum_decl_node(p, p.t_decl[tid]);
        if node < 0 { return FV_UNKNOWN; }
        if (p.t_flags[tid] & TF_ENUM_VAR) != 0 { return FV_NO; }
        return FV_YES;
    }
    if k == TK_ARRAY {
        let ak = p.t_akind[tid];
        if ak == AK_FIXED { return FV_YES; }
        if ak == AK_LIMITED {
            let c = p.t_cap[tid];
            if c == CAP_DYNAMIC { return FV_NO; }
            if c == CAP_UNKNOWN { return FV_UNKNOWN; }
            return FV_YES;
        }
        if ak == AK_VAR || ak == AK_GROW || ak == AK_GROWSHRINK { return FV_NO; }
        return FV_UNKNOWN;
    }
    if k == TK_STRUCT {
        let node = struct_decl_node(p, p.t_decl[tid]);
        if node < 0 { return FV_UNKNOWN; }
        if p.nodes[node].aux == 1 { return FV_NO; }
        var unk = false;
        var c = p.nodes[node].first;
        var steps = 0;
        while c >= 0 && steps < 2048 {
            steps++;
            let n = p.nodes[c];
            if n.kind == NK_FIELD && n.binding >= 0 {
                let r = type_is_fixed_class_depth(p, struct_field_type(p, n.binding), depth + 1);
                if r == FV_NO { return FV_NO; }
                if r == FV_UNKNOWN { unk = true; }
            }
            c = n.next;
        }
        return if unk { FV_UNKNOWN } else { FV_YES };
    }
    if k == TK_REF {
        let w = p.t_lenstore[tid];
        if w < 0 { return FV_UNKNOWN; }
        if w == 9 { return FV_NO; }
        return FV_YES;
    }
    return FV_YES;
}
