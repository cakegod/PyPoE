namespace lint;
import std;
import .tokens;
import .syntax;

fn type_stop(mode: i64, w: const u8[:]) -> bool {
    if w == "" { return true; }
    if mode == 0 || mode == 4 { // let/field/param annotations
        return w == "=" || w == "," || w == ";" || w == ")" || w == "}" || w == "{" || w == "=>" || w == ":";
    }
    if mode == 1 { // function result
        return w == "{" || w == ";" || w == "}" || w == "=>";
    }
    if mode == 2 { // cast type
        return w == "+" || w == "-" || w == "*" || w == "/" || w == "%" || w == "==" || w == "!="
            || w == "<=" || w == ">=" || w == "&&" || w == "||"
            || w == "&" || w == "|" || w == "^" || w == "," || w == ";" || w == ")" || w == "]"
            || w == "}" || w == "{" || w == ":" || w == "?" || w == "=" || w == "." || w == "as"
            || w == "=>" || w == ".." || w == ".==" || w == ".!=";
    }
    if mode == 3 { // type alias target
        return w == ";" || w == "}";
    }
    return false;
}

// Decide whether `<` at the current token opens generic type arguments in a
// cast target. Comparisons such as `n as i64 < other` stay expressions.
fn type_generic_ahead(p: Program&) -> bool {
    if cur(p) != "<" { return false; }
    var k = p.pos + 1;
    var depth = 1;
    var n = 0;
    while k < p.tokens.len && n < 128 {
        let w = tok_text(p, k);
        if w == "<" { depth++; }
        else if w == ">" {
            depth--;
            if depth == 0 { return true; }
        } else if w == ">>" {
            depth -= 2;
            if depth <= 0 { return true; }
        } else if w == ";" || w == "}" || w == "{" || w == "=>" || w == "="
            || w == "&&" || w == "||" || w == "==" || w == "!=" || w == ".==" || w == ".!="
            || w == "+" || w == "-" || w == "/" || w == "%" || w == "?" || w == "as" {
            return false;
        }
        k++;
        n++;
    }
    return false;
}

// Consume a type expression without creating value nodes. This is the only
// path for annotations, aliases, enum payloads and cast targets, so an array
// type such as T[T.len] can never be mistaken for a value index expression.
fn skip_type(p: Program&, mode: i64) {
    var par = 0;
    var br = 0;
    var brace = 0;
    var ang = 0;
    var steps = 0;
    while p.pos < p.tokens.len && steps < 512 {
        let w = cur(p);
        if par == 0 && br == 0 && brace == 0 && ang == 0 && type_stop(mode, w) { return; }
        if w == "(" { par++; }
        else if w == ")" {
            if par > 0 { par--; } else { return; }
        } else if w == "[" { br++; }
        else if w == "]" {
            if br > 0 { br--; } else { return; }
        } else if w == "{" { brace++; }
        else if w == "}" {
            if brace > 0 { brace--; } else { return; }
        } else if w == "<" {
            if br == 0 {
                if mode == 2 && ang == 0 && !type_generic_ahead(p) { return; }
                ang++;
            }
        } else if w == ">" {
            if br == 0 {
                if ang > 0 { ang--; } else { return; }
            }
        } else if w == ">>" {
            if br == 0 {
                if ang >= 2 { ang -= 2; }
                else if ang == 1 { ang = 0; }
                else { return; }
            }
        }
        p.pos++;
        steps++;
    }
}

struct TypeCursor { pos: i64, gt: i64 }

fn add_type(p: Program&, kind: i64) -> i64 {
    let idx = p.t_kind.len;
    p.t_kind.push(kind);
    p.t_elem.push(-1);
    p.t_akind.push(AK_UNKNOWN);
    p.t_cap.push(CAP_UNKNOWN);
    p.t_lenstore.push(0);
    p.t_decl.push(-1);
    p.t_scope.push(-1);
    p.t_use.push(0);
    p.t_name_start.push(-1);
    p.t_name_end.push(-1);
    p.t_flags.push(0);
    p.t_pool_start.push(-1);
    p.t_pool_end.push(-1);
    p.t_args_start.push(-1);
    p.t_args_len.push(0);
    p.t_size.push(-2);
    p.t_linear.push(-1);
    p.t_relref.push(-1);
    p.t_bytes.push(-1);
    return idx;
}

fn type_prim_kind(w: const u8[:]) -> i64 {
    if w == "bool" { return TK_BOOL; }
    if w == "i8" { return TK_I8; }
    if w == "i16" { return TK_I16; }
    if w == "i32" { return TK_I32; }
    if w == "i64" { return TK_I64; }
    if w == "u8" { return TK_U8; }
    if w == "u16" { return TK_U16; }
    if w == "u32" { return TK_U32; }
    if w == "u64" { return TK_U64; }
    if w == "f32" { return TK_F32; }
    if w == "f64" { return TK_F64; }
    if w == "varint" { return TK_VARINT; }
    return -1;
}

fn decode_uint_text(raw: const u8[:]) -> i64 {
    if raw.len == 0 { return -1; }
    var i = 0;
    var base: i64 = 10;
    if raw.len >= 2 && raw[0] == '0' && (raw[1] == 'x' || raw[1] == 'X') { base = 16; i = 2; }
    var value: i64 = 0;
    var digits = 0;
    while i < raw.len {
        let c = raw[i];
        i++;
        if c == '_' { continue; }
        var d: i64 = -1;
        if c >= '0' && c <= '9' { d = c - '0'; }
        else if c >= 'a' && c <= 'f' { d = c - 'a' + 10; }
        else if c >= 'A' && c <= 'F' { d = c - 'A' + 10; }
        if d < 0 || d >= base { return -1; }
        if value > (9223372036854775807 - d) / base { return -1; }
        value = value * base + d;
        digits++;
    }
    if digits == 0 { return -1; }
    return value;
}

fn tok_uint_value(p: Program&, k: i64, end: i64) -> i64 {
    if k < 0 || k >= end || k >= p.tokens.len { return -1; }
    if p.tokens[k].kind == TK_INT && k + 1 == end {
        return decode_uint_text(tok_text(p, k));
    }
    return -1;
}

fn lenstore_of(w: const u8[:]) -> i64 {
    if w == "u8" { return 1; }
    if w == "u16" { return 2; }
    if w == "u32" { return 4; }
    if w == "u64" { return 8; }
    if w == "varint" { return 9; }
    return -1;
}

fn type_arg_apply(p: Program&, tid: i64, flags: i64) {
    if tid >= 0 && tid < p.t_kind.len { p.t_flags[tid] = p.t_flags[tid] | flags; }
}

fn type_consume_close(c: TypeCursor&) -> bool {
    if c.gt > 0 { c.gt = 0; return true; }
    return false;
}

fn add_ref_type(p: Program&, sub: i64, flags: i64, optional: i64, width: i64, inpool: i64, pool_start: i64, pool_end: i64) -> i64 {
    let t = add_type(p, TK_REF);
    p.t_elem[t] = sub;
    p.t_lenstore[t] = width;
    p.t_flags[t] = flags | (if optional != 0 { TF_OPTIONAL } else { 0 }) | (if inpool != 0 { TF_INPOOL } else { 0 });
    p.t_pool_start[t] = pool_start;
    p.t_pool_end[t] = pool_end;
    return t;
}

fn add_array_type(p: Program&, sub: i64, akind: i64, cap: i64, lenstore: i64, flags: i64) -> i64 {
    let t = add_type(p, TK_ARRAY);
    p.t_elem[t] = sub;
    p.t_akind[t] = akind;
    p.t_cap[t] = cap;
    p.t_lenstore[t] = lenstore;
    p.t_flags[t] = flags;
    return t;
}

fn add_slice_type(p: Program&, sub: i64, flags: i64) -> i64 {
    let t = add_type(p, TK_SLICE);
    p.t_elem[t] = sub;
    p.t_flags[t] = flags;
    return t;
}

// Parse one type from the already-tokenized annotation range. The cursor is
// separate from p.pos; type parsing never creates value nodes or rescans the
// source text. Unsupported constructs become TK_UNKNOWN after consumption.
recursive fn parse_type_cursor(p: Program&, c: TypeCursor&, end: i64, scope: i64) -> i64 {
    var flags: i64 = 0;
    var tries = 0;
    while c.pos < end && tries < 8 {
        tries++;
        let w = tok_text(p, c.pos);
        if w == "linear" { flags = flags | TF_LINEAR; c.pos++; continue; }
        if w == "const" { flags = flags | TF_CONST; c.pos++; continue; }
        break;
    }
    var t = parse_type_primary_cursor(p, c, end, scope);
    if t < 0 { return -1; }
    var pending = flags;
    tries = 0;
    while c.pos < end && tries < 64 {
        tries++;
        let w = tok_text(p, c.pos);
        if w == "[" {
            let inside = c.pos + 1;
            var close = inside;
            var depth = 0;
            while close < end {
                let x = tok_text(p, close);
                if x == "[" { depth++; }
                else if x == "]" {
                    if depth == 0 { break; }
                    depth--;
                }
                close++;
            }
            let n = close - inside;
            if n == 1 && tok_text(p, inside) == ":" {
                t = add_slice_type(p, t, pending);
                pending = 0;
            } else if n > 0 && tok_text(p, inside) == ".." {
                var cap = CAP_DYNAMIC;
                if n > 1 { cap = tok_uint_value(p, inside + 1, close); if cap < 0 { cap = CAP_UNKNOWN; } }
                t = add_array_type(p, t, AK_LIMITED, cap, 0, 0);
            } else if n > 0 && tok_text(p, inside) == ">" && n > 1 && tok_text(p, inside + 1) == ".." {
                let k = tok_text(p, inside + 2);
                let kind = if k == "<" { AK_GROWSHRINK } else if n == 2 { AK_GROW } else { AK_UNKNOWN };
                t = add_array_type(p, t, kind, CAP_UNKNOWN, 0, 0);
            } else if n == 0 {
                t = add_array_type(p, t, AK_VAR, CAP_UNKNOWN, 4, 0);
            } else if n == 1 && lenstore_of(tok_text(p, inside)) > 0 {
                t = add_array_type(p, t, AK_VAR, CAP_UNKNOWN, lenstore_of(tok_text(p, inside)), 0);
            } else {
                var cap = tok_uint_value(p, inside, close);
                if cap < 0 { cap = CAP_UNKNOWN; }
                t = add_array_type(p, t, AK_FIXED, cap, 0, 0);
            }
            c.pos = if close < end { close + 1 } else { end };
            continue;
        }
        if w == "&" {
            c.pos++;
            var width:  i64 = 0;
            var inpool: i64 = 0;
            var ps = -1;
            var pe = -1;
            if c.pos < end && tok_text(p, c.pos) == "<" {
                c.pos++;
                let ww = tok_text(p, c.pos);
                let ls = lenstore_of(ww);
                width = if ls > 0 { ls } else { -1 };
                c.pos++;
                if c.pos < end && tok_text(p, c.pos) == "in" {
                    c.pos++;
                    inpool = 1;
                    if c.pos < end {
                        ps = tok_start(p, c.pos);
                        pe = tok_end(p, c.pos);
                        c.pos++;
                        while c.pos + 1 < end && tok_text(p, c.pos) == "::" {
                            c.pos++;
                            pe = tok_end(p, c.pos);
                            c.pos++;
                        }
                    }
                }
                if c.pos < end && tok_text(p, c.pos) == ">" { c.pos++; }
                else if c.pos < end && tok_text(p, c.pos) == ">>" { c.pos++; c.gt = 1; }
            }
            t = add_ref_type(p, t, pending, 0, width, inpool, ps, pe);
            pending = 0;
            continue;
        }
        if w == "?" {
            c.pos++;
            if p.t_kind[t] == TK_REF {
                p.t_flags[t] = p.t_flags[t] | TF_OPTIONAL;
                if pending != 0 { p.t_flags[t] = p.t_flags[t] | pending; pending = 0; }
            } else {
                t = add_ref_type(p, t, pending, 1, 0, 0, -1, -1);
                pending = 0;
            }
            continue;
        }
        if w == "." {
            c.pos++;
            if c.pos < end && word_at(p, c.pos) { c.pos++; }
            t = add_type(p, TK_UNKNOWN);
            continue;
        }
        if w == ".." {
            c.pos++;
            type_arg_apply(p, t, TF_ENUM_VAR);
            continue;
        }
        break;
    }
    if pending != 0 { type_arg_apply(p, t, pending); }
    return t;
}

recursive fn parse_type_primary_cursor(p: Program&, c: TypeCursor&, end: i64, scope: i64) -> i64 {
    if c.pos >= end { return add_type(p, TK_UNKNOWN); }
    let start_tok = c.pos;
    let w = tok_text(p, c.pos);
    let prim = type_prim_kind(w);
    if prim >= 0 {
        c.pos++;
        if c.pos < end && (tok_text(p, c.pos) == "in" || tok_text(p, c.pos) == "upto") {
            c.pos++;
            while c.pos < end && (word_at(p, c.pos) || tok_text(p, c.pos) == "::") { c.pos++; }
            return add_type(p, TK_UNKNOWN);
        }
        return add_type(p, prim);
    }
    if w == "(" {
        c.pos++;
        let inner = parse_type_cursor(p, c, end, scope);
        if c.pos < end && tok_text(p, c.pos) == ")" { c.pos++; }
        return inner;
    }
    if w == "fn" {
        c.pos++;
        var depth = 0;
        while c.pos < end {
            let x = tok_text(p, c.pos);
            let before = c.pos;
            if x == "(" || x == "[" || x == "<" { depth++; c.pos++; continue; }
            if x == ")" || x == "]" || x == ">" {
                if depth == 0 && x == ")" { break; }
                if depth > 0 { depth--; c.pos++; continue; }
            }
            if depth == 0 && (x == "," || x == ";" || x == "{" || x == "}") { break; }
            if depth == 0 && x == "->" {
                c.pos++;
                let _ = parse_type_cursor(p, c, end, scope);
                break;
            }
            c.pos = before + 1;
        }
        return add_type(p, TK_FN);
    }
    if word_at(p, c.pos) {
        var nstart = tok_start(p, c.pos);
        var nend = tok_end(p, c.pos);
        c.pos++;
        var qualified = false;
        while c.pos + 1 < end && tok_text(p, c.pos) == "::" && word_at(p, c.pos + 1) {
            qualified = true;
            c.pos++;
            nstart = tok_start(p, c.pos);
            nend = tok_end(p, c.pos);
            c.pos++;
        }
        let t = add_type(p, if qualified { TK_UNKNOWN } else { TK_NAMED });
        p.t_name_start[t] = nstart;
        p.t_name_end[t] = nend;
        p.t_scope[t] = scope;
        p.t_use[t] = tok_start(p, start_tok);
        if !qualified && c.pos < end && tok_text(p, c.pos) == "<" {
            c.pos++;
            let astart = p.t_args.len;
            var alen = 0;
            var steps = 0;
            while c.pos < end && steps < 128 {
                steps++;
                if c.gt > 0 { c.gt = 0; break; }
                let x = tok_text(p, c.pos);
                if x == ">" { c.pos++; break; }
                if x == ">>" { c.pos++; c.gt = 1; break; }
                let before = c.pos;
                let arg = parse_type_cursor(p, c, end, scope);
                p.t_args.push(arg);
                alen++;
                if c.pos < end && tok_text(p, c.pos) == "," { c.pos++; continue; }
                if c.gt > 0 { c.gt = 0; break; }
                if c.pos < end && tok_text(p, c.pos) == ">" { c.pos++; break; }
                if c.pos < end && tok_text(p, c.pos) == ">>" { c.pos++; c.gt = 1; break; }
                if c.pos == before { c.pos++; }
            }
            p.t_args_start[t] = astart;
            p.t_args_len[t] = alen;
        }
        return t;
    }
    c.pos++;
    return add_type(p, TK_UNKNOWN);
}

fn parse_type_tokens(p: Program&, from_tok: i64, to_tok: i64, scope: i64) -> i64 {
    if from_tok < 0 || to_tok <= from_tok || from_tok >= p.tokens.len { return -1; }
    var c = TypeCursor { pos: from_tok, gt: 0 };
    return parse_type_cursor(p, c, to_tok, scope);
}

fn classify_type(p: Program&, from_tok: i64, to_tok: i64) -> i64 {
    var k = from_tok;
    while k < to_tok {
        let w = tok_text(p, k);
        if w == "const" || w == "linear" { k++; continue; }
        break;
    }
    if k >= to_tok { return TY_UNKNOWN; }
    let first = tok_text(p, k);
    if first == "fn" { return TY_FN; }
    var kind = TY_UNKNOWN;
    if first == "i8" || first == "i16" || first == "i32" || first == "i64"
        || first == "u8" || first == "u16" || first == "u32" || first == "u64"
        || first == "f32" || first == "f64" || first == "bool" || first == "varint" {
        kind = TY_SCALAR;
    } else if first == "(" {
        kind = TY_UNKNOWN;
    } else {
        kind = TY_CUSTOM;
    }
    var saw_bracket = false;
    var saw_ref = false;
    var par = 0;
    var ang = 0;
    k++;
    while k < to_tok {
        let w = tok_text(p, k);
        if w == "(" { par++; }
        else if w == ")" { if par > 0 { par--; } }
        else if w == "<" { ang++; }
        else if w == ">" { if ang > 0 { ang--; } }
        else if w == ">>" { if ang >= 2 { ang -= 2; } else if ang == 1 { ang = 0; } }
        else if par == 0 && ang == 0 {
            if w == "[" {
                saw_bracket = true;
                let inner = tok_text(p, k + 1);
                if inner == ":" { return TY_SLICE; }
            } else if w == "&" { saw_ref = true; }
        }
        k++;
    }
    if saw_bracket { return TY_ARRAY; }
    if saw_ref { return TY_REF; }
    return kind;
}

let TF_RESOLVING = 32;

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

fn type_copy(p: Program&, dst: i64, src: i64, extra_flags: i64) {
    if dst < 0 || src < 0 || dst >= p.t_kind.len || src >= p.t_kind.len { return; }
    let keep = p.t_flags[dst] & (TF_CONST | TF_LINEAR | TF_ENUM_VAR);
    p.t_kind[dst] = p.t_kind[src];
    p.t_elem[dst] = p.t_elem[src];
    p.t_akind[dst] = p.t_akind[src];
    p.t_cap[dst] = p.t_cap[src];
    p.t_lenstore[dst] = p.t_lenstore[src];
    p.t_decl[dst] = p.t_decl[src];
    p.t_flags[dst] = (p.t_flags[src] | keep | extra_flags) & ~TF_RESOLVING;
    p.t_pool_start[dst] = p.t_pool_start[src];
    p.t_pool_end[dst] = p.t_pool_end[src];
    p.t_args_start[dst] = p.t_args_start[src];
    p.t_args_len[dst] = p.t_args_len[src];
    p.t_size[dst] = -2;
    p.t_linear[dst] = -1;
    p.t_relref[dst] = -1;
    p.t_bytes[dst] = -1;
}

fn type_new_copy(p: Program&, src: i64, flags: i64) -> i64 {
    let dst = add_type(p, p.t_kind[src]);
    type_copy(p, dst, src, flags);
    return dst;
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

fn struct_is_root(p: Program&, decl_binding: i64) -> bool {
    let node = struct_decl_node(p, decl_binding);
    return node >= 0 && p.nodes[node].aux == 1;
}

fn enum_decl_node(p: Program&, bi: i64) -> i64 {
    if bi < 0 || bi >= p.bindings.len { return -1; }
    let d = p.bindings[bi].decl;
    if d < 0 || d >= p.nodes.len { return -1; }
    if p.nodes[d].kind != NK_ENUM { return -1; }
    return d;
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
    var by = FV_NO;
    if k == TK_UNKNOWN || k == TK_NAMED || k == TK_GENERIC {
        lin = FV_UNKNOWN; rel = FV_UNKNOWN; by = FV_UNKNOWN;
    } else if k == TK_ENUM {
        // The compiler's HoldsLinear has no enum case: valid enum payloads
        // cannot hold linear values (BuildVariant rejects them).
        lin = FV_NO; by = FV_NO;
        let node = enum_decl_node(p, p.t_decl[tid]);
        if node < 0 { rel = FV_UNKNOWN; }
        else {
            var rv = FV_NO;
            var c = p.nodes[node].first;
            var steps = 0;
            while c >= 0 && steps < 2048 {
                steps++;
                let n = p.nodes[c];
                if n.kind == NK_FIELD && n.binding >= 0 {
                    let ft = struct_field_type(p, n.binding);
                    type_props(p, ft, depth + 1);
                    var fr = FV_UNKNOWN;
                    if ft >= 0 && ft < p.t_kind.len {
                        fr = if p.t_relref[ft] < 0 { FV_UNKNOWN } else { p.t_relref[ft] };
                    }
                    if fr == FV_YES { rv = FV_YES; }
                    else if fr == FV_UNKNOWN && rv != FV_YES { rv = FV_UNKNOWN; }
                }
                c = n.next;
            }
            rel = rv;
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
            let ek = p.t_kind[e];
            if ek == TK_U8 { by = FV_YES; }
            else if ek == TK_UNKNOWN || ek == TK_NAMED || ek == TK_GENERIC { by = FV_UNKNOWN; }
            else { by = FV_NO; }
        } else { lin = FV_UNKNOWN; rel = FV_UNKNOWN; by = FV_UNKNOWN; }
    } else if k == TK_SLICE {
        let e = p.t_elem[tid];
        if e >= 0 && e < p.t_kind.len {
            let ek = p.t_kind[e];
            if ek == TK_U8 { by = FV_YES; }
            else if ek == TK_UNKNOWN || ek == TK_NAMED || ek == TK_GENERIC { by = FV_UNKNOWN; }
            else { by = FV_NO; }
        } else { by = FV_UNKNOWN; }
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
    p.t_bytes[tid] = by;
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

fn type_is_bytes(p: Program&, tid: i64, depth: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return FV_UNKNOWN; }
    type_props(p, tid, depth);
    let v = p.t_bytes[tid];
    if v < 0 { return FV_UNKNOWN; }
    return v;
}

// Exact compiler TypeEq, tri-state. Unknown/generic types are never assumed
// equal. TF_CONST and TF_LINEAR take part at every nesting level.
recursive fn type_equal(p: Program&, a: i64, b: i64, depth: i64) -> i64 {
    if a < 0 || b < 0 || a >= p.t_kind.len || b >= p.t_kind.len || depth > 32 { return FV_UNKNOWN; }
    let ka = p.t_kind[a];
    let kb = p.t_kind[b];
    if ka == TK_UNKNOWN || kb == TK_UNKNOWN || ka == TK_NAMED || kb == TK_NAMED { return FV_UNKNOWN; }
    if ka == TK_GENERIC || kb == TK_GENERIC {
        if ka != TK_GENERIC || kb != TK_GENERIC { return FV_NO; }
        if p.t_decl[a] >= 0 && p.t_decl[a] == p.t_decl[b] { return FV_YES; }
        return FV_UNKNOWN;
    }
    if ka != kb { return FV_NO; }
    let fa = p.t_flags[a];
    let fb = p.t_flags[b];
    if (fa & (TF_CONST | TF_LINEAR)) != (fb & (TF_CONST | TF_LINEAR)) { return FV_NO; }
    if ka == TK_BOOL || ka == TK_I8 || ka == TK_I16 || ka == TK_I32 || ka == TK_I64
        || ka == TK_U8 || ka == TK_U16 || ka == TK_U32 || ka == TK_U64
        || ka == TK_F32 || ka == TK_F64 || ka == TK_VARINT || ka == TK_FN { return FV_YES; }
    if ka == TK_STRUCT || ka == TK_ENUM {
        if p.t_decl[a] < 0 || p.t_decl[b] < 0 { return FV_UNKNOWN; }
        if p.t_decl[a] != p.t_decl[b] { return FV_NO; }
        if ka == TK_ENUM && ((fa & TF_ENUM_VAR) != (fb & TF_ENUM_VAR)) { return FV_NO; }
        let sa = p.t_args_start[a];
        let la = p.t_args_len[a];
        let sb = p.t_args_start[b];
        let lb = p.t_args_len[b];
        if la != lb { return FV_NO; }
        var unk = false;
        for j in 0..la {
            if sa < 0 || sb < 0 || sa + j >= p.t_args.len || sb + j >= p.t_args.len { return FV_UNKNOWN; }
            let eq = type_equal(p, p.t_args[sa + j], p.t_args[sb + j], depth + 1);
            if eq == FV_NO { return FV_NO; }
            if eq == FV_UNKNOWN { unk = true; }
        }
        return if unk { FV_UNKNOWN } else { FV_YES };
    }
    if ka == TK_SLICE {
        return type_equal(p, p.t_elem[a], p.t_elem[b], depth + 1);
    }
    if ka == TK_REF {
        if ((fa & TF_OPTIONAL) != 0) != ((fb & TF_OPTIONAL) != 0) { return FV_NO; }
        let wa = p.t_lenstore[a];
        let wb = p.t_lenstore[b];
        if wa < 0 || wb < 0 { return FV_UNKNOWN; }
        if wa != wb { return FV_NO; }
        let pa = (fa & TF_INPOOL) != 0;
        let pb = (fb & TF_INPOOL) != 0;
        if pa != pb { return FV_NO; }
        var pool_eq = FV_YES;
        if pa && pb {
            let da = p.t_decl[a];
            let db = p.t_decl[b];
            if da >= 0 && db >= 0 {
                pool_eq = if da == db { FV_YES } else { FV_NO };
            } else {
                let sa = p.t_pool_start[a];
                let sb = p.t_pool_start[b];
                if sa >= 0 && sb >= 0 && p.t_pool_end[a] > sa && p.t_pool_end[b] > sb {
                    let na = p.source[sa..p.t_pool_end[a]];
                    let nb = p.source[sb..p.t_pool_end[b]];
                    pool_eq = if na != nb { FV_NO } else { FV_UNKNOWN };
                } else { pool_eq = FV_UNKNOWN; }
            }
        }
        let sub_eq = type_equal(p, p.t_elem[a], p.t_elem[b], depth + 1);
        if pool_eq == FV_NO || sub_eq == FV_NO { return FV_NO; }
        if pool_eq == FV_YES && sub_eq == FV_YES { return FV_YES; }
        return FV_UNKNOWN;
    }
    if ka == TK_ARRAY {
        let aka = p.t_akind[a];
        let akb = p.t_akind[b];
        if aka == AK_UNKNOWN || akb == AK_UNKNOWN { return FV_UNKNOWN; }
        if aka != akb { return FV_NO; }
        let sub_eq = type_equal(p, p.t_elem[a], p.t_elem[b], depth + 1);
        if sub_eq == FV_NO { return FV_NO; }
        var size_eq = FV_YES;
        if aka == AK_FIXED || aka == AK_LIMITED {
            let ca = p.t_cap[a];
            let cb = p.t_cap[b];
            if ca == CAP_UNKNOWN || cb == CAP_UNKNOWN { size_eq = FV_UNKNOWN; }
            else if aka == AK_LIMITED {
                if (ca == CAP_DYNAMIC) != (cb == CAP_DYNAMIC) { size_eq = FV_NO; }
                else if ca == CAP_DYNAMIC && cb == CAP_DYNAMIC { size_eq = FV_YES; }
                else if ca == cb { size_eq = FV_YES; }
                else { size_eq = FV_NO; }
            } else if ca == cb { size_eq = FV_YES; }
            else { size_eq = FV_NO; }
        } else if aka == AK_VAR {
            let la = p.t_lenstore[a];
            let lb = p.t_lenstore[b];
            let na = if la < 0 { 4 } else { la };
            let nb = if lb < 0 { 4 } else { lb };
            if na != nb { size_eq = FV_NO; }
        }
        if size_eq == FV_NO { return FV_NO; }
        if size_eq == FV_YES && sub_eq == FV_YES { return FV_YES; }
        return FV_UNKNOWN;
    }
    return FV_UNKNOWN;
}

// Value load semantics from TypeCheck::LoadType: a const non-ref value loads
// as a plain copy, a relative reference as a plain reference, varint as i64.
fn load_type(p: Program&, tid: i64) -> i64 {
    if tid < 0 || tid >= p.t_kind.len { return -1; }
    let k = p.t_kind[tid];
    if k == TK_VARINT {
        let t = add_type(p, TK_I64);
        return t;
    }
    if (p.t_flags[tid] & TF_CONST) != 0 && k != TK_REF && k != TK_SLICE {
        // Compiler PlainOf: a const value loads as a plain copy, clearing
        // the outer const and linear qualifiers (ref/slice keep theirs).
        let t = type_new_copy(p, tid, 0);
        p.t_flags[t] = p.t_flags[t] & ~(TF_CONST | TF_LINEAR);
        return t;
    }
    if k == TK_REF && p.t_lenstore[tid] < 0 { return -1; }
    if k == TK_REF && p.t_lenstore[tid] > 0 {
        let t = add_type(p, TK_REF);
        p.t_elem[t] = p.t_elem[tid];
        p.t_lenstore[t] = 0;
        p.t_flags[t] = p.t_flags[tid] & (TF_CONST | TF_LINEAR | TF_OPTIONAL);
        return t;
    }
    return tid;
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
