namespace lint;
import std;
import .lexer;
import .syntax;

fn tok_text(p: Program&, i: i64) -> const u8[:] {
    if i < 0 || i >= p.tokens.len { return ""; }
    let t = p.tokens[i];
    return p.source[t.start..t.end];
}
fn cur(p: Program&) -> const u8[:] { return tok_text(p, p.pos); }
fn tok_is(p: Program&, i: i64, text: const u8[:]) -> bool { return tok_text(p, i) == text; }
fn at(p: Program&, text: const u8[:]) -> bool { return cur(p) == text; }
fn take(p: Program&, text: const u8[:]) -> bool {
    if cur(p) != text { return false; }
    p.pos++;
    return true;
}
fn tok_start(p: Program&, i: i64) -> i64 {
    if i < 0 || i >= p.tokens.len { return p.source.len; }
    return p.tokens[i].start;
}
fn tok_end(p: Program&, i: i64) -> i64 {
    if i < 0 || i >= p.tokens.len { return p.source.len; }
    return p.tokens[i].end;
}
fn prev_end(p: Program&) -> i64 {
    if p.pos <= 0 { return 0; }
    return p.tokens[p.pos - 1].end;
}
fn word_at(p: Program&, i: i64) -> bool {
    if i < 0 || i >= p.tokens.len { return false; }
    let t = p.tokens[i];
    return t.kind == TK_IDENT && t.start < t.end && letter(p.source[t.start]);
}

fn is_qualifier(w: const u8[:]) -> bool {
    return w == "export" || w == "inline" || w == "checkfree" || w == "trusted"
        || w == "simd" || w == "recursive" || w == "thread_fn" || w == "deprecated"
        || w == "coro" || w == "extern";
}
fn starts_fn(p: Program&) -> bool {
    if p.pos < p.tokens.len && cur(p) == "fn" { return true; }
    var k = p.pos;
    var n = 0;
    while k < p.tokens.len && n < 24 {
        let w = tok_text(p, k);
        if w == "fn" { return true; }
        if p.tokens[k].kind == TK_STRING { k++; n++; continue; }
        if !is_qualifier(w) { return false; }
        k++;
        if w == "deprecated" && k < p.tokens.len && p.tokens[k].kind == TK_STRING {
            k++;
            if k < p.tokens.len && tok_text(p, k) == "(" {
                var depth = 0;
                while k < p.tokens.len {
                    let x = tok_text(p, k);
                    if x == "(" { depth++; }
                    else if x == ")" { depth--; if depth <= 0 { k++; break; } }
                    k++;
                }
            }
        }
        n++;
    }
    return false;
}
fn starts_struct(p: Program&) -> bool {
    return cur(p) == "struct" || (cur(p) == "root" && tok_is(p, p.pos + 1, "struct"));
}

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
            || w == "<=" || w == ">=" || w == "<" || w == ">" || w == "&&" || w == "||"
            || w == "&" || w == "|" || w == "^" || w == "," || w == ";" || w == ")" || w == "]"
            || w == "}" || w == "{" || w == ":" || w == "?" || w == "=" || w == "." || w == "as"
            || w == "=>" || w == ".." || w == ".==" || w == ".!=";
    }
    if mode == 3 { // type alias target
        return w == ";" || w == "}";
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
            if br == 0 { ang++; }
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

fn brace_has_arrow(p: Program&) -> bool {
    var k = p.pos;
    if tok_text(p, k) != "{" { return false; }
    k++;
    var depth = 0;
    var n = 0;
    while k < p.tokens.len && n < 256 {
        let w = tok_text(p, k);
        if depth == 0 && w == "}" { return false; }
        if depth == 0 && w == ";" { return false; }
        if depth == 0 && w == "=>" { return true; }
        if w == "{" || w == "(" || w == "[" { depth++; }
        else if w == "}" || w == ")" || w == "]" {
            if depth > 0 { depth--; } else { return false; }
        }
        k++;
        n++;
    }
    return false;
}

fn pattern_name(p: Program&, k: i64) -> bool {
    if !word_at(p, k) { return false; }
    let w = tok_text(p, k);
    return w != "_" && w != "let" && w != "var" && w != "const" && w != "mut" && w != "in"
        && w != "const" && w != "linear" && w != "fn" && w != "self" && w != "true" && w != "false";
}
fn add_pattern_bindings(p: Program&, from_tok: i64, to_tok: i64, kind: i64, vis: i64, decl: i64) {
    var k = from_tok;
    var in_type = false;
    var par = 0;
    var br = 0;
    while k < to_tok {
        let w = tok_text(p, k);
        if par == 0 && br == 0 && w == "," { in_type = false; k++; continue; }
        if par == 0 && br == 0 && w == ":" { in_type = true; k++; continue; }
        if w == "(" { par++; k++; continue; }
        if w == ")" { if par > 0 { par--; } k++; continue; }
        if w == "[" { br++; k++; continue; }
        if w == "]" { if br > 0 { br--; } k++; continue; }
        if !in_type && pattern_name(p, k) {
            add_binding(p, k, kind, vis, TY_UNKNOWN, -1, -1, decl);
        }
        k++;
    }
}

fn generic_ahead(p: Program&) -> bool {
    if cur(p) != "<" { return false; }
    var k = p.pos + 1;
    var depth = 1;
    var n = 0;
    while k < p.tokens.len && n < 128 {
        let w = tok_text(p, k);
        if w == "<" { depth++; }
        else if w == ">" {
            depth--;
            if depth == 0 {
                let next = tok_text(p, k + 1);
                return next == "(" || next == "{" || next == "::";
            }
        } else if w == ">>" {
            depth -= 2;
            if depth <= 0 {
                let next = tok_text(p, k + 1);
                return next == "(" || next == "{" || next == "::";
            }
        } else if w == ";" || w == "}" || w == "=" || w == "=>" || w == "&&" || w == "||" || w == "[" || w == "]" {
            return false;
        }
        k++;
        n++;
    }
    return false;
}

fn skip_generic_args(p: Program&) {
    if cur(p) != "<" { return; }
    var depth = 0;
    var n = 0;
    while p.pos < p.tokens.len && n < 128 {
        let w = cur(p);
        p.pos++;
        n++;
        if w == "<" { depth++; }
        else if w == ">" {
            depth--;
            if depth <= 0 { return; }
        } else if w == ">>" {
            depth -= 2;
            if depth <= 0 { return; }
        } else if w == ";" || w == "}" { return; }
    }
}

fn bin_prec(w: const u8[:]) -> i64 {
    if w == "||" { return 1; }
    if w == "&&" { return 2; }
    if w == "==" || w == "!=" || w == ".==" || w == ".!=" { return 3; }
    if w == "<" || w == "<=" || w == ">" || w == ">=" { return 4; }
    if w == "|" { return 5; }
    if w == "^" { return 6; }
    if w == "&" { return 7; }
    if w == "<<" || w == ">>" { return 8; }
    if w == "+" || w == "-" { return 9; }
    if w == "*" || w == "/" || w == "%" { return 10; }
    return 0;
}
fn assign_op(w: const u8[:]) -> bool {
    return w == "=" || w == ".=" || w == "+=" || w == "-=" || w == "*=" || w == "/=" || w == "%="
        || w == "<<=" || w == ">>=" || w == "&=" || w == "|=" || w == "^=";
}

recursive fn parse_expr(p: Program&, allow_lit: bool) -> i64 {
    return parse_expr_prec(p, 1, allow_lit);
}

recursive fn parse_expr_prec(p: Program&, min_prec: i64, allow_lit: bool) -> i64 {
    if p.pos >= p.tokens.len { return -1; }
    let w = cur(p);
    if w == "-" || w == "!" || w == "~" || w == "&" {
        let op_tok = p.pos;
        let start = tok_start(p, op_tok);
        p.pos++;
        let operand = parse_expr_prec(p, 11, allow_lit);
        let end = if operand >= 0 { p.nodes[operand].end } else { tok_end(p, op_tok) };
        let n = new_node(p, NK_UNARY, start, end);
        p.nodes[n].a = operand;
        p.nodes[n].b = tok_start(p, op_tok);
        add_child(p, n, operand);
        return n;
    }
    var left = parse_primary(p, allow_lit);
    if left < 0 { return -1; }
    left = parse_postfix(p, left, allow_lit);
    while p.pos < p.tokens.len {
        let op = cur(p);
        let prec = bin_prec(op);
        if prec == 0 || prec < min_prec { break; }
        let op_start = tok_start(p, p.pos);
        p.pos++;
        let right = parse_expr_prec(p, prec + 1, allow_lit);
        let end = if right >= 0 { p.nodes[right].end } else { op_start + op.len };
        let n = new_node(p, NK_BINARY, p.nodes[left].start, end);
        p.nodes[n].a = left;
        p.nodes[n].b = right;
        p.nodes[n].c = op_start;
        add_child(p, n, left);
        add_child(p, n, right);
        left = n;
    }
    return left;
}

recursive fn parse_primary(p: Program&, allow_lit: bool) -> i64 {
    if p.pos >= p.tokens.len { return -1; }
    let tok = p.pos;
    let w = cur(p);
    let start = tok_start(p, tok);
    if w == "if" { return parse_if(p); }
    if w == "match" { return parse_match(p); }
    if w == "loop" {
        p.pos++;
        let body = if at(p, "{") { parse_block(p) } else { -1 };
        let end = if body >= 0 { p.nodes[body].end } else { tok_end(p, tok) };
        let n = new_node(p, NK_LOOP, start, end);
        add_child(p, n, body);
        return n;
    }
    if w == "block" {
        p.pos++;
        let body = if at(p, "{") { parse_block(p) } else { -1 };
        let end = if body >= 0 { p.nodes[body].end } else { tok_end(p, tok) };
        let n = new_node(p, NK_BLOCK, start, end);
        add_child(p, n, body);
        return n;
    }
    if w == "const" && (tok_is(p, p.pos + 1, "if") || tok_is(p, p.pos + 1, "for") || tok_is(p, p.pos + 1, "assert")) {
        p.pos++;
        let n = if at(p, "if") { parse_if(p) } else if at(p, "for") { parse_for(p) } else { parse_assert(p) };
        if n >= 0 && p.nodes[n].kind != NK_FOR { p.nodes[n].start = start; }
        return n;
    }
    if w == "{" && allow_lit { return parse_block(p); }
    if w == "(" {
        p.pos++;
        var first = -1;
        while p.pos < p.tokens.len && !at(p, ")") {
            if at(p, ",") { p.pos++; continue; }
            let before = p.pos;
            let e = parse_expr(p, true);
            if first < 0 { first = e; }
            if e >= 0 && p.pos == before { p.pos++; }
            else if p.pos < p.tokens.len && at(p, ",") { p.pos++; }
            else if !at(p, ")") && p.pos == before { p.pos++; }
        }
        let close = p.pos;
        if at(p, ")") { p.pos++; }
        let end = tok_end(p, close);
        let n = new_node(p, NK_PAREN, start, end);
        if first >= 0 { add_child(p, n, first); p.nodes[n].a = first; }
        return n;
    }
    if w == "[" {
        return parse_array_literal(p);
    }
    if w == "::" {
        p.pos++;
        var base = -1;
        if word_at(p, p.pos) {
            let name_tok = p.pos;
            p.pos++;
            base = new_node(p, NK_NAME, tok_start(p, name_tok), tok_end(p, name_tok));
        }
        let end = if base >= 0 { p.nodes[base].end } else { tok_end(p, tok) };
        let n = new_node(p, NK_PATH, start, end);
        add_child(p, n, base);
        p.nodes[n].a = base;
        return n;
    }
    let t = p.tokens[tok];
    if t.kind == TK_INT {
        p.pos++;
        return new_node(p, NK_INT, t.start, t.end);
    }
    if t.kind == TK_FLOAT {
        p.pos++;
        return new_node(p, NK_FLOAT, t.start, t.end);
    }
    if t.kind == TK_STRING {
        p.pos++;
        return new_node(p, NK_STRING, t.start, t.end);
    }
    if t.kind == TK_CHAR {
        p.pos++;
        return new_node(p, NK_CHAR, t.start, t.end);
    }
    if w == "true" || w == "false" {
        p.pos++;
        return new_node(p, NK_BOOL, t.start, t.end);
    }
    if w == "null" {
        p.pos++;
        return new_node(p, NK_NULL, t.start, t.end);
    }
    if w == "self" {
        p.pos++;
        return new_node(p, NK_SELF, t.start, t.end);
    }
    if word_at(p, p.pos) {
        p.pos++;
        return new_node(p, NK_NAME, t.start, t.end);
    }
    // Tolerant recovery for fragments and syntax errors: keep a node for the
    // token so traversal always advances.
    p.pos++;
    return new_node(p, NK_UNKNOWN, t.start, t.end);
}

recursive fn parse_postfix(p: Program&, initial: i64, allow_lit: bool) -> i64 {
    if initial < 0 { return initial; }
    var node = initial;
    var steps = 0;
    while p.pos < p.tokens.len && steps < 256 {
        steps++;
        let w = cur(p);
        if w == "::" {
            p.pos++;
            var end_tok = p.pos - 1;
            if word_at(p, p.pos) {
                end_tok = p.pos;
                p.pos++;
            }
            let n = new_node(p, NK_PATH, p.nodes[node].start, tok_end(p, end_tok));
            add_child(p, n, node);
            p.nodes[n].a = node;
            node = n;
            continue;
        }
        if w == "." {
            p.pos++;
            let field_idx = p.pos;
            if word_at(p, field_idx) {
                p.pos++;
                let n = new_node(p, NK_MEMBER, p.nodes[node].start, tok_end(p, field_idx));
                p.nodes[n].a = node;
                p.nodes[n].b = tok_start(p, field_idx);
                p.nodes[n].c = tok_end(p, field_idx);
                add_child(p, n, node);
                node = n;
                continue;
            }
            continue;
        }
        if w == "(" {
            let open_tok = p.pos;
            p.pos++;
            let n = new_node(p, NK_CALL, p.nodes[node].start, tok_end(p, open_tok));
            p.nodes[n].a = node;
            add_child(p, n, node);
            while p.pos < p.tokens.len && !at(p, ")") {
                if at(p, ",") { p.pos++; continue; }
                let before = p.pos;
                let arg = parse_expr(p, true);
                add_child(p, n, arg);
                if p.pos == before { p.pos++; }
                else if at(p, ",") { p.pos++; }
            }
            let close_tok = p.pos;
            if at(p, ")") { p.pos++; }
            p.nodes[n].end = tok_end(p, close_tok);
            node = n;
            continue;
        }
        if w == "[" {
            let open_tok = p.pos;
            let open_start = tok_start(p, open_tok);
            p.pos++;
            if at(p, "]") {
                let close_tok = p.pos;
                p.pos++;
                let n = new_node(p, NK_INDEX, p.nodes[node].start, tok_end(p, close_tok));
                p.nodes[n].a = node;
                p.nodes[n].b = -1;
                p.nodes[n].c = open_start;
                add_child(p, n, node);
                node = n;
                continue;
            }
            if at(p, "..") {
                p.pos++;
                var end_expr = -1;
                if !at(p, "]") && p.pos < p.tokens.len { end_expr = parse_expr(p, true); }
                let close_tok = p.pos;
                if at(p, "]") { p.pos++; }
                let n = new_node(p, NK_SLICE, p.nodes[node].start, tok_end(p, close_tok));
                p.nodes[n].a = node;
                p.nodes[n].b = end_expr;
                add_child(p, n, node);
                add_child(p, n, end_expr);
                node = n;
                continue;
            }
            let first = parse_expr(p, true);
            if at(p, "..") {
                p.pos++;
                var end_expr = -1;
                if !at(p, "]") && p.pos < p.tokens.len { end_expr = parse_expr(p, true); }
                let close_tok = p.pos;
                if at(p, "]") { p.pos++; }
                let n = new_node(p, NK_SLICE, p.nodes[node].start, tok_end(p, close_tok));
                p.nodes[n].a = node;
                p.nodes[n].b = first;
                p.nodes[n].c = end_expr;
                add_child(p, n, node);
                add_child(p, n, first);
                add_child(p, n, end_expr);
                node = n;
                continue;
            }
            let close_tok = p.pos;
            if at(p, "]") { p.pos++; }
            let n = new_node(p, NK_INDEX, p.nodes[node].start, tok_end(p, close_tok));
            p.nodes[n].a = node;
            p.nodes[n].b = first;
            p.nodes[n].c = open_start;
            add_child(p, n, node);
            add_child(p, n, first);
            node = n;
            continue;
        }
        if w == "as" {
            let as_tok = p.pos;
            p.pos++;
            var unchecked = false;
            if at(p, "!") { unchecked = true; p.pos++; }
            let type_tok = p.pos;
            skip_type(p, 2);
            let type_end = if p.pos > type_tok { prev_end(p) } else { tok_end(p, as_tok) };
            let n = new_node(p, NK_CAST, p.nodes[node].start, type_end);
            p.nodes[n].a = tok_start(p, as_tok);
            p.nodes[n].b = if unchecked { 1 } else { 0 };
            p.nodes[n].c = if type_tok < p.tokens.len { tok_start(p, type_tok) } else { -1 };
            add_child(p, n, node);
            node = n;
            continue;
        }
        if w == "++" || w == "--" {
            let op_tok = p.pos;
            p.pos++;
            let n = new_node(p, NK_UNARY, p.nodes[node].start, tok_end(p, op_tok));
            p.nodes[n].a = node;
            p.nodes[n].b = tok_end(p, op_tok) - 2;
            add_child(p, n, node);
            node = n;
            continue;
        }
        if w == "<" && generic_ahead(p) {
            skip_generic_args(p);
            continue;
        }
        if w == "{" && allow_lit {
            let n = p.nodes[node].kind;
            if n == NK_CALL {
                let blk = parse_block(p);
                add_child(p, node, blk);
                extend_node(p, node, p.nodes[blk].end);
                continue;
            }
            if n == NK_NAME || n == NK_PATH || n == NK_MEMBER {
                node = parse_struct_literal(p, node);
                continue;
            }
        }
        break;
    }
    return node;
}

recursive fn parse_struct_literal(p: Program&, base: i64) -> i64 {
    let open_tok = p.pos;
    let start = p.nodes[base].start;
    p.pos++;
    let n = new_node(p, NK_STRUCT_LIT, start, tok_end(p, open_tok));
    p.nodes[n].a = base;
    add_child(p, n, base);
    var steps = 0;
    while p.pos < p.tokens.len && !at(p, "}") && steps < 512 {
        steps++;
        if at(p, ",") { p.pos++; continue; }
        let before = p.pos;
        if word_at(p, p.pos) && tok_is(p, p.pos + 1, ":") {
            p.pos += 2;
        }
        let value = parse_expr(p, true);
        add_child(p, n, value);
        if p.pos == before { p.pos++; }
        if at(p, ",") { p.pos++; }
    }
    let close_tok = p.pos;
    if at(p, "}") { p.pos++; }
    p.nodes[n].end = tok_end(p, close_tok);
    return n;
}

recursive fn parse_array_literal(p: Program&) -> i64 {
    let open_tok = p.pos;
    let start = tok_start(p, open_tok);
    p.pos++;
    let n = new_node(p, NK_ARRAY, start, tok_end(p, open_tok));
    if at(p, "]") {
        let close_tok = p.pos;
        p.pos++;
        p.nodes[n].end = tok_end(p, close_tok);
        return n;
    }
    if at(p, "..") {
        p.pos++;
        if !at(p, "]") && p.pos < p.tokens.len {
            let cap = parse_expr(p, true);
            add_child(p, n, cap);
        }
        let close_tok = p.pos;
        if at(p, "]") { p.pos++; }
        p.nodes[n].end = tok_end(p, close_tok);
        return n;
    }
    var first = parse_expr(p, true);
    if first >= 0 { add_child(p, n, first); p.nodes[n].a = first; }
    if at(p, ";") {
        p.pos++;
        let count = parse_expr(p, true);
        add_child(p, n, count);
        p.nodes[n].b = count;
        p.nodes[n].kind = NK_ARRAY_REP;
    } else {
        while at(p, ",") {
            p.pos++;
            if at(p, "]") { break; }
            if p.pos >= p.tokens.len { break; }
            let before = p.pos;
            let item = parse_expr(p, true);
            add_child(p, n, item);
            if p.pos == before { p.pos++; }
        }
    }
    let close_tok = p.pos;
    if at(p, "]") { p.pos++; }
    p.nodes[n].end = tok_end(p, close_tok);
    return n;
}

recursive fn parse_assert(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let cond = parse_expr(p, false);
    let end = if cond >= 0 { p.nodes[cond].end } else { tok_end(p, start_tok) };
    let n = new_node(p, NK_OTHER, start, end);
    add_child(p, n, cond);
    p.nodes[n].a = cond;
    while p.pos < p.tokens.len && !at(p, ";") && !at(p, "}") { p.pos++; }
    if at(p, ";") { p.pos++; p.nodes[n].end = prev_end(p); }
    return n;
}

recursive fn parse_block(p: Program&) -> i64 {
    if !at(p, "{") { return -1; }
    let open_tok = p.pos;
    let start = tok_start(p, open_tok);
    let is_lambda = brace_has_arrow(p);
    let old_scope = p.scope;
    let s = new_scope(p, old_scope, 1, start);
    p.scope = s;
    p.pos++;
    let n = new_node(p, NK_BLOCK, start, tok_end(p, open_tok));
    p.nodes[n].a = if is_lambda { 1 } else { 0 };
    if is_lambda {
        let pat_start = p.pos;
        while p.pos < p.tokens.len && !at(p, "=>") && !at(p, "}") { p.pos++; }
        let pat_end = p.pos;
        add_pattern_bindings(p, pat_start, pat_end, BK_LAMBDA, start, n);
        if at(p, "=>") { p.pos++; }
    }
    var steps = 0;
    while p.pos < p.tokens.len && !at(p, "}") && steps < 4096 {
        steps++;
        let before = p.pos;
        parse_stmt(p, n);
        if p.pos == before { p.pos++; }
    }
    let close_tok = p.pos;
    if at(p, "}") { p.pos++; }
    p.nodes[n].end = tok_end(p, close_tok);
    close_scope(p, s, p.nodes[n].end);
    p.scope = old_scope;
    return n;
}

recursive fn parse_if(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let cond = parse_expr(p, false);
    var then_node = -1;
    if at(p, "{") { then_node = parse_block(p); }
    else if p.pos < p.tokens.len {
        let before = p.pos;
        let temp = new_node(p, NK_BLOCK, tok_start(p, p.pos), tok_start(p, p.pos));
        parse_stmt(p, temp);
        if p.pos == before { p.pos++; }
        p.nodes[temp].end = prev_end(p);
        then_node = temp;
    }
    var else_node = -1;
    if at(p, "else") {
        p.pos++;
        if at(p, "if") { else_node = parse_if(p); }
        else if at(p, "{") { else_node = parse_block(p); }
        else {
            let before = p.pos;
            let temp = new_node(p, NK_BLOCK, tok_start(p, p.pos), tok_start(p, p.pos));
            parse_stmt(p, temp);
            if p.pos == before { p.pos++; }
            p.nodes[temp].end = prev_end(p);
            else_node = temp;
        }
    }
    var end = if else_node >= 0 { p.nodes[else_node].end }
        else if then_node >= 0 { p.nodes[then_node].end }
        else if cond >= 0 { p.nodes[cond].end }
        else { tok_end(p, start_tok) };
    let n = new_node(p, NK_IF, start, end);
    p.nodes[n].a = cond;
    p.nodes[n].b = then_node;
    p.nodes[n].c = else_node;
    add_child(p, n, cond);
    add_child(p, n, then_node);
    add_child(p, n, else_node);
    return n;
}

recursive fn parse_while(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let cond = parse_expr(p, false);
    let body = if at(p, "{") { parse_block(p) } else { -1 };
    let end = if body >= 0 { p.nodes[body].end } else if cond >= 0 { p.nodes[cond].end } else { tok_end(p, start_tok) };
    let n = new_node(p, NK_WHILE, start, end);
    p.nodes[n].a = cond;
    p.nodes[n].b = body;
    add_child(p, n, cond);
    add_child(p, n, body);
    return n;
}

recursive fn parse_for(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let pat_start = p.pos;
    var par = 0;
    var br = 0;
    while p.pos < p.tokens.len {
        let w = cur(p);
        if w == "(" { par++; }
        else if w == ")" { if par > 0 { par--; } }
        else if w == "[" { br++; }
        else if w == "]" { if br > 0 { br--; } }
        else if par == 0 && br == 0 && w == "in" { break; }
        else if par == 0 && br == 0 && (w == "{" || w == "}" || w == ";") { break; }
        p.pos++;
    }
    let pat_end = p.pos;
    if at(p, "in") { p.pos++; }
    let pat_start_off = if pat_start < pat_end { tok_start(p, pat_start) } else { start };
    let pat_end_off = if pat_start < pat_end { tok_end(p, pat_end - 1) } else { start };
    let simple = pat_end - pat_start == 1 && word_at(p, pat_start) && tok_text(p, pat_start) != "_";
    let pat_node = new_node(p, if simple { NK_PAT_NAME } else { NK_PAT }, pat_start_off, pat_end_off);
    if simple { p.nodes[pat_node].a = tok_start(p, pat_start); }

    var iterable = parse_expr(p, false);
    if at(p, "..") {
        let dots_tok = p.pos;
        p.pos++;
        let rhs = parse_expr(p, false);
        let end = if rhs >= 0 { p.nodes[rhs].end } else { tok_end(p, dots_tok) };
        let rstart = if iterable >= 0 { p.nodes[iterable].start } else { tok_start(p, dots_tok) };
        let r = new_node(p, NK_RANGE, rstart, end);
        p.nodes[r].a = iterable;
        p.nodes[r].b = rhs;
        add_child(p, r, iterable);
        add_child(p, r, rhs);
        iterable = r;
    }
    let old_scope = p.scope;
    let loop_scope = new_scope(p, old_scope, 3, if iterable >= 0 { p.nodes[iterable].end } else { start });
    p.scope = loop_scope;
    add_pattern_bindings(p, pat_start, pat_end, BK_LOOP, if iterable >= 0 { p.nodes[iterable].end } else { start }, pat_node);
    var body = -1;
    if at(p, "{") { body = parse_block(p); }
    let endt = if body >= 0 { p.nodes[body].end } else if iterable >= 0 { p.nodes[iterable].end } else { tok_end(p, start_tok) };
    close_scope(p, loop_scope, endt);
    p.scope = old_scope;
    let n = new_node(p, NK_FOR, start, endt);
    p.nodes[n].a = pat_node;
    p.nodes[n].b = iterable;
    p.nodes[n].c = body;
    add_child(p, n, pat_node);
    add_child(p, n, iterable);
    add_child(p, n, body);
    return n;
}

recursive fn parse_match(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let scrutinee = parse_expr(p, false);
    let n = new_node(p, NK_MATCH, start, if scrutinee >= 0 { p.nodes[scrutinee].end } else { tok_end(p, start_tok) });
    p.nodes[n].a = scrutinee;
    add_child(p, n, scrutinee);
    let old_scope = p.scope;
    let match_scope = new_scope(p, old_scope, 4, if scrutinee >= 0 { p.nodes[scrutinee].end } else { start });
    p.scope = match_scope;
    if at(p, "{") { p.pos++; }
    var steps = 0;
    while p.pos < p.tokens.len && !at(p, "}") && steps < 1024 {
        steps++;
        if at(p, ",") { p.pos++; continue; }
        let arm_start_tok = p.pos;
        let arm_start = tok_start(p, arm_start_tok);
        let arm_scope = new_scope(p, match_scope, 5, arm_start);
        p.scope = arm_scope;
        var seen_variant = false;
        var par = 0;
        var br = 0;
        var brace = 0;
        var prev_dot = false;
        while p.pos < p.tokens.len && !at(p, "=>") && !at(p, "}") {
            let w = cur(p);
            if par == 0 && br == 0 && brace == 0 && w == "," { seen_variant = false; prev_dot = false; p.pos++; continue; }
            if w == "(" { par++; }
            else if w == ")" { if par > 0 { par--; } }
            else if w == "[" { br++; }
            else if w == "]" { if br > 0 { br--; } }
            else if w == "{" { brace++; }
            else if w == "}" { if brace > 0 { brace--; } }
            if par == 0 && br == 0 && brace == 0 && word_at(p, p.pos) && w != "_" {
                if prev_dot { prev_dot = false; }
                else if !seen_variant { seen_variant = true; }
                else {
                    add_binding(p, p.pos, BK_PATTERN, arm_start, TY_UNKNOWN, -1, -1, n);
                }
            }
            prev_dot = w == "." || w == "::";
            p.pos++;
        }
        if at(p, "=>") { p.pos++; }
        var body = -1;
        if at(p, "{") { body = parse_block(p); }
        else if p.pos < p.tokens.len { body = parse_expr(p, true); }
        var arm_end = if body >= 0 { p.nodes[body].end } else { prev_end(p) };
        if at(p, ",") { p.pos++; arm_end = prev_end(p); }
        close_scope(p, arm_scope, arm_end);
        p.scope = match_scope;
        let arm = new_node(p, NK_ARM, arm_start, arm_end);
        add_child(p, arm, body);
        add_child(p, n, arm);
        extend_node(p, n, arm_end);
        if p.pos == arm_start_tok { p.pos++; }
    }
    let close_tok = p.pos;
    if at(p, "}") { p.pos++; }
    p.nodes[n].end = tok_end(p, close_tok);
    close_scope(p, match_scope, p.nodes[n].end);
    p.scope = old_scope;
    return n;
}

recursive fn parse_guard(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let cond = parse_expr(p, false);
    var body = -1;
    if at(p, "else") {
        p.pos++;
        if at(p, "{") { body = parse_block(p); }
        else {
            let before = p.pos;
            body = new_node(p, NK_BLOCK, tok_start(p, p.pos), tok_start(p, p.pos));
            parse_stmt(p, body);
            if p.pos == before { p.pos++; }
        }
    } else if at(p, ";") { p.pos++; }
    let end = if body >= 0 { p.nodes[body].end } else if cond >= 0 { p.nodes[cond].end } else { tok_end(p, start_tok) };
    let n = new_node(p, NK_GUARD, start, end);
    p.nodes[n].a = cond;
    p.nodes[n].b = body;
    add_child(p, n, cond);
    add_child(p, n, body);
    return n;
}

recursive fn parse_defer(p: Program&, parent: i64) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    let n = new_node(p, NK_DEFER, start, tok_end(p, start_tok));
    add_child(p, parent, n);
    p.pos++;
    if at(p, "{") {
        let body = parse_block(p);
        add_child(p, n, body);
        p.nodes[n].a = body;
        extend_node(p, n, p.nodes[body].end);
    } else if p.pos < p.tokens.len {
        let before = p.pos;
        parse_stmt(p, n);
        if p.pos == before { p.pos++; }
        p.nodes[n].end = prev_end(p);
    }
    return n;
}

recursive fn parse_return(p: Program&) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    var value = -1;
    if p.pos < p.tokens.len && !at(p, ";") && !at(p, "}") && !at(p, "from") {
        value = parse_expr(p, true);
    }
    if at(p, "from") {
        p.pos++;
        while p.pos < p.tokens.len && !at(p, ";") && !at(p, "}") { p.pos++; }
    }
    if at(p, ";") { p.pos++; }
    let end = prev_end(p);
    let n = new_node(p, NK_RETURN, start, end);
    p.nodes[n].a = value;
    add_child(p, n, value);
    return n;
}

recursive fn parse_let(p: Program&, parent: i64) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    let kw = cur(p);
    let kind = if kw == "var" { BK_VAR } else if kw == "const" { BK_CONST } else { BK_LET };
    p.pos++;
    let pat_start = p.pos;
    var par = 0;
    var br = 0;
    while p.pos < p.tokens.len {
        let w = cur(p);
        if w == "(" { par++; }
        else if w == ")" { if par > 0 { par--; } }
        else if w == "[" { br++; }
        else if w == "]" { if br > 0 { br--; } }
        else if par == 0 && br == 0 && (w == ":" || w == "=" || w == ".=" || w == ";" || w == "{" || w == "}" || w == "=>") { break; }
        p.pos++;
    }
    let pat_end = p.pos;
    var type_kind = TY_UNKNOWN;
    var type_start = -1;
    var type_end = -1;
    if at(p, ":") {
        p.pos++;
        let tt = p.pos;
        type_start = tok_start(p, tt);
        skip_type(p, 4);
        type_end = prev_end(p);
        type_kind = classify_type(p, tt, p.pos);
    }
    let n = new_node(p, NK_LET, start, tok_end(p, start_tok));
    add_child(p, parent, n);
    p.nodes[n].a = pat_start;
    p.nodes[n].b = pat_end;
    if at(p, "=") || at(p, ".=") {
        p.pos++;
        let init = parse_expr(p, true);
        add_child(p, n, init);
        p.nodes[n].c = init;
    }
    if at(p, ";") { p.pos++; }
    let end = prev_end(p);
    p.nodes[n].end = end;
    add_pattern_bindings_typed(p, pat_start, pat_end, kind, end, n, type_kind, type_start, type_end);
    return n;
}

fn add_pattern_bindings_typed(p: Program&, from_tok: i64, to_tok: i64, kind: i64, vis: i64, decl: i64, type_kind: i64, type_start: i64, type_end: i64) {
    var k = from_tok;
    while k < to_tok {
        if word_at(p, k) {
            let w = tok_text(p, k);
            if w != "_" && w != "let" && w != "var" && w != "const" && w != "mut" && w != "in" {
                add_binding(p, k, kind, vis, type_kind, type_start, type_end, decl);
            }
        }
        k++;
    }
}

recursive fn parse_fn(p: Program&, parent: i64) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    var steps = 0;
    while p.pos < p.tokens.len && !at(p, "fn") && steps < 32 {
        if p.tokens[p.pos].kind == TK_STRING { p.pos++; steps++; continue; }
        if cur(p) == "deprecated" {
            p.pos++;
            if p.pos < p.tokens.len && p.tokens[p.pos].kind == TK_STRING { p.pos++; }
            if at(p, "(") {
                var depth = 0;
                while p.pos < p.tokens.len {
                    let x = cur(p);
                    if x == "(" { depth++; }
                    else if x == ")" { depth--; if depth <= 0 { p.pos++; break; } }
                    p.pos++;
                }
            }
        } else { p.pos++; }
        steps++;
    }
    if at(p, "fn") { p.pos++; }
    let outer_scope = p.scope;
    // Qualified declaration names: keep the final segment as the binding.
    var name_idx = -1;
    if at(p, "::") { p.pos++; }
    while word_at(p, p.pos) {
        name_idx = p.pos;
        p.pos++;
        if at(p, "::") { p.pos++; continue; }
        break;
    }
    let fn_node = new_node(p, NK_FN, start, tok_end(p, start_tok));
    p.nodes[fn_node].a = name_idx;
    if name_idx >= 0 {
        add_binding(p, name_idx, BK_FN, p.scopes[outer_scope].start, TY_FN, -1, -1, fn_node);
    }
    let fn_scope = new_scope(p, outer_scope, 2, start);
    p.scope = fn_scope;
    if at(p, "<") { parse_generic_params(p, fn_node); }
    if at(p, "(") {
        p.pos++;
        var pguard = 0;
        while p.pos < p.tokens.len && !at(p, ")") && pguard < 512 {
            pguard++;
            if at(p, ",") { p.pos++; continue; }
            let param_start_tok = p.pos;
            let param_start = tok_start(p, param_start_tok);
            let param = new_node(p, NK_PARAM, param_start, param_start);
            let name_start_tok = p.pos;
            var par = 0;
            var br = 0;
            while p.pos < p.tokens.len {
                let w = cur(p);
                if w == "(" { par++; }
                else if w == ")" {
                    if par > 0 { par--; } else { break; }
                } else if w == "[" { br++; }
                else if w == "]" { if br > 0 { br--; } }
                else if par == 0 && br == 0 && (w == ":" || w == "=" || w == ",") { break; }
                p.pos++;
            }
            let name_end_tok = p.pos;
            var found_name = -1;
            var k = name_start_tok;
            while k < name_end_tok {
                if word_at(p, k) {
                    let w = tok_text(p, k);
                    if w != "&" && w != "_" && w != "mut" && w != "var" && w != "let" {
                        found_name = k;
                        break;
                    }
                }
                k++;
            }
            var tkind = TY_UNKNOWN;
            var tstart = -1;
            var tend = -1;
            if at(p, ":") {
                p.pos++;
                let tt = p.pos;
                tstart = tok_start(p, tt);
                skip_type(p, 4);
                tend = prev_end(p);
                tkind = classify_type(p, tt, p.pos);
            }
            if found_name >= 0 {
                add_binding(p, found_name, BK_PARAM, start, tkind, tstart, tend, param);
            }
            if at(p, "=") {
                p.pos++;
                let def = parse_expr(p, true);
                add_child(p, param, def);
                p.nodes[param].a = def;
            }
            p.nodes[param].end = prev_end(p);
            add_child(p, fn_node, param);
            if at(p, ",") { p.pos++; }
            if p.pos == param_start_tok { p.pos++; }
        }
        if at(p, ")") { p.pos++; }
    }
    if at(p, "->") {
        p.pos++;
        skip_type(p, 1);
    }
    // A coroutine header may name yield/resume rules before the body; skip
    // tokens that are not the opening brace or terminator.
    while p.pos < p.tokens.len && !at(p, "{") && !at(p, ";") && !starts_fn(p) {
        if at(p, "}") { break; }
        let before = p.pos;
        skip_type(p, 1);
        if p.pos == before { p.pos++; }
        break;
    }
    if at(p, "{") {
        let body = parse_block(p);
        add_child(p, fn_node, body);
        p.nodes[fn_node].b = body;
        p.nodes[fn_node].end = p.nodes[body].end;
    } else if at(p, ";") {
        p.pos++;
        p.nodes[fn_node].end = prev_end(p);
    } else {
        p.nodes[fn_node].end = prev_end(p);
    }
    close_scope(p, fn_scope, p.nodes[fn_node].end);
    p.scope = outer_scope;
    add_child(p, parent, fn_node);
    return fn_node;
}

fn parse_generic_params(p: Program&, owner: i64) {
    if !at(p, "<") { return; }
    p.pos++;
    var par = 0;
    var angle = 0;
    var at_start = true;
    var steps = 0;
    while p.pos < p.tokens.len && steps < 256 {
        steps++;
        let w = cur(p);
        if par == 0 && angle == 0 && w == ">" { p.pos++; return; }
        if par == 0 && angle == 0 && w == ">>" { p.pos++; return; }
        if par == 0 && angle == 0 && w == "," { at_start = true; p.pos++; continue; }
        if at_start && word_at(p, p.pos) && w != "const" && w != "linear" {
            add_binding(p, p.pos, BK_TYPE, p.scopes[p.scope].start, TY_UNKNOWN, -1, -1, owner);
            at_start = false;
        }
        if w == "(" { par++; }
        else if w == ")" { if par > 0 { par--; } }
        else if w == "<" { angle++; }
        else if w == ">" { if angle > 0 { angle--; } }
        else if w == ">>" { if angle >= 2 { angle -= 2; } else if angle == 1 { angle = 0; } }
        p.pos++;
    }
}

recursive fn parse_struct(p: Program&, parent: i64) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    if at(p, "root") { p.pos++; }
    if at(p, "struct") { p.pos++; }
    let outer_scope = p.scope;
    var name_idx = -1;
    if word_at(p, p.pos) {
        name_idx = p.pos;
        p.pos++;
    }
    let node = new_node(p, NK_STRUCT, start, tok_end(p, start_tok));
    if name_idx >= 0 {
        add_binding(p, name_idx, BK_STRUCT, p.scopes[outer_scope].start, TY_CUSTOM, -1, -1, node);
    }
    let struct_scope = new_scope(p, outer_scope, 6, start);
    p.scope = struct_scope;
    if at(p, "<") { parse_generic_params(p, node); }
    if at(p, "{") { p.pos++; }
    var steps = 0;
    while p.pos < p.tokens.len && !at(p, "}") && steps < 1024 {
        steps++;
        if at(p, ",") { p.pos++; continue; }
        let field_start_tok = p.pos;
        let field_start = tok_start(p, field_start_tok);
        var field_name = -1;
        if word_at(p, p.pos) {
            field_name = p.pos;
            p.pos++;
        } else { p.pos++; if p.pos == field_start_tok { p.pos++; } continue; }
        var tkind = TY_UNKNOWN;
        var tstart = -1;
        var tend = -1;
        if at(p, ":") {
            p.pos++;
            let tt = p.pos;
            tstart = tok_start(p, tt);
            skip_type(p, 4);
            tend = prev_end(p);
            tkind = classify_type(p, tt, p.pos);
        }
        let field = new_node(p, NK_FIELD, field_start, prev_end(p));
        if field_name >= 0 {
            add_binding(p, field_name, BK_FIELD, start, tkind, tstart, tend, field);
        }
        if at(p, "=") {
            p.pos++;
            let def = parse_expr(p, true);
            add_child(p, field, def);
            p.nodes[field].a = def;
        }
        p.nodes[field].end = prev_end(p);
        add_child(p, node, field);
        if at(p, ",") { p.pos++; }
        if p.pos == field_start_tok { p.pos++; }
    }
    let close_tok = p.pos;
    if at(p, "}") { p.pos++; }
    p.nodes[node].end = tok_end(p, close_tok);
    close_scope(p, struct_scope, p.nodes[node].end);
    p.scope = outer_scope;
    add_child(p, parent, node);
    return node;
}

recursive fn parse_enum(p: Program&, parent: i64) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    let outer_scope = p.scope;
    var name_idx = -1;
    if word_at(p, p.pos) {
        name_idx = p.pos;
        p.pos++;
    }
    let node = new_node(p, NK_ENUM, start, tok_end(p, start_tok));
    if name_idx >= 0 {
        add_binding(p, name_idx, BK_ENUM, p.scopes[outer_scope].start, TY_CUSTOM, -1, -1, node);
    }
    let enum_scope = new_scope(p, outer_scope, 7, start);
    p.scope = enum_scope;
    if at(p, "<") { parse_generic_params(p, node); }
    if at(p, "{") { p.pos++; }
    var steps = 0;
    while p.pos < p.tokens.len && !at(p, "}") && steps < 2048 {
        steps++;
        if at(p, ",") { p.pos++; continue; }
        let variant_start = p.pos;
        if word_at(p, p.pos) {
            add_binding(p, p.pos, BK_PATTERN, start, TY_UNKNOWN, -1, -1, node);
        }
        var par = 0;
        var br = 0;
        var brace = 0;
        var angle = 0;
        while p.pos < p.tokens.len {
            let w = cur(p);
            if w == "(" { par++; }
            else if w == ")" { if par > 0 { par--; } }
            else if w == "[" { br++; }
            else if w == "]" { if br > 0 { br--; } }
            else if w == "{" { brace++; }
            else if w == "}" {
                if brace > 0 { brace--; } else if par == 0 && br == 0 { break; }
            } else if w == "<" { angle++; }
            else if w == ">" { if angle > 0 { angle--; } }
            else if w == ">>" { if angle >= 2 { angle -= 2; } else if angle == 1 { angle = 0; } }
            if par == 0 && br == 0 && brace == 0 && angle == 0 && w == "," { break; }
            p.pos++;
        }
        if at(p, ",") { p.pos++; }
        if p.pos == variant_start { p.pos++; }
    }
    let close_tok = p.pos;
    if at(p, "}") { p.pos++; }
    p.nodes[node].end = tok_end(p, close_tok);
    close_scope(p, enum_scope, p.nodes[node].end);
    p.scope = outer_scope;
    add_child(p, parent, node);
    return node;
}

recursive fn parse_type_alias(p: Program&, parent: i64) -> i64 {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    var name_idx = -1;
    if word_at(p, p.pos) {
        name_idx = p.pos;
        p.pos++;
    }
    if at(p, "<") {
        // Skip generic alias parameters without creating value nodes.
        var depth = 0;
        var n = 0;
        while p.pos < p.tokens.len && n < 128 {
            let w = cur(p);
            p.pos++;
            n++;
            if w == "<" { depth++; }
            else if w == ">" { depth--; if depth <= 0 { break; } }
            else if w == ">>" { depth -= 2; if depth <= 0 { break; } }
        }
    }
    if at(p, "=") { p.pos++; }
    let type_tok = p.pos;
    let type_start = tok_start(p, type_tok);
    skip_type(p, 3);
    let type_end = prev_end(p);
    let kind = classify_type(p, type_tok, p.pos);
    let node = new_node(p, NK_TYPEALIAS, start, type_end);
    if at(p, ";") { p.pos++; p.nodes[node].end = prev_end(p); }
    if name_idx >= 0 {
        let binding_idx = add_binding(p, name_idx, BK_TYPE, p.scopes[p.scope].start, kind, type_start, type_end, node);
        let t = p.tokens[name_idx];
        p.aliases.push(AliasDecl {
            name_start: t.start, name_end: t.end, scope: p.scope,
            type_start: type_start, type_end: type_end, kind: kind, resolved: kind,
        });
        p.nodes[node].a = binding_idx;
    }
    add_child(p, parent, node);
    return node;
}

fn parse_import(p: Program&, parent: i64) {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    while p.pos < p.tokens.len && !at(p, ";") && !at(p, "}") { p.pos++; }
    let n = new_node(p, NK_IMPORT, start, prev_end(p));
    if at(p, ";") { p.pos++; p.nodes[n].end = prev_end(p); }
    add_child(p, parent, n);
}

fn parse_extern_block(p: Program&, parent: i64) {
    let start_tok = p.pos;
    let start = tok_start(p, start_tok);
    p.pos++;
    while p.pos < p.tokens.len && !at(p, "{") && !at(p, ";") { p.pos++; }
    if at(p, "{") {
        var depth = 0;
        var steps = 0;
        while p.pos < p.tokens.len && steps < 4096 {
            let w = cur(p);
            if w == "{" { depth++; }
            else if w == "}" { depth--; if depth <= 0 { p.pos++; break; } }
            p.pos++;
            steps++;
        }
    } else if at(p, ";") { p.pos++; }
    let n = new_node(p, NK_EXTERN, start, prev_end(p));
    add_child(p, parent, n);
}

recursive fn parse_stmt(p: Program&, parent: i64) {
    if p.pos >= p.tokens.len { return; }
    if at(p, ";") { p.pos++; return; }
    if at(p, "import") { parse_import(p, parent); return; }
    if at(p, "namespace") {
        let start = tok_start(p, p.pos);
        p.pos++;
        while p.pos < p.tokens.len && !at(p, ";") && !at(p, "}") { p.pos++; }
        if at(p, ";") { p.pos++; }
        let n = new_node(p, NK_OTHER, start, prev_end(p));
        add_child(p, parent, n);
        return;
    }
    if starts_struct(p) { parse_struct(p, parent); return; }
    if at(p, "enum") { parse_enum(p, parent); return; }
    if at(p, "type") { parse_type_alias(p, parent); return; }
    if at(p, "extern") {
        var k = p.pos + 1;
        var is_fn = false;
        var n = 0;
        while k < p.tokens.len && n < 16 {
            let w = tok_text(p, k);
            if w == "fn" { is_fn = true; break; }
            if !is_qualifier(w) { break; }
            k++;
            n++;
        }
        if is_fn { parse_fn(p, parent); return; }
        parse_extern_block(p, parent);
        return;
    }
    if starts_fn(p) { parse_fn(p, parent); return; }
    if at(p, "let") || at(p, "var") || (at(p, "const") && !tok_is(p, p.pos + 1, "if") && !tok_is(p, p.pos + 1, "for") && !tok_is(p, p.pos + 1, "assert")) {
        parse_let(p, parent);
        return;
    }
    if at(p, "if") { attach(p, parent, parse_if(p)); return; }
    if at(p, "while") { attach(p, parent, parse_while(p)); return; }
    if at(p, "for") { attach(p, parent, parse_for(p)); return; }
    if at(p, "guard") { attach(p, parent, parse_guard(p)); return; }
    if at(p, "defer") { parse_defer(p, parent); return; }
    if at(p, "match") { attach(p, parent, parse_match(p)); return; }
    if at(p, "loop") { attach(p, parent, parse_primary(p, true)); return; }
    if at(p, "block") { attach(p, parent, parse_primary(p, true)); return; }
    if at(p, "return") { attach(p, parent, parse_return(p)); return; }
    if at(p, "break") || at(p, "continue") {
        let start_tok = p.pos;
        let start = tok_start(p, start_tok);
        let is_break = at(p, "break");
        p.pos++;
        if is_break {
            if !at(p, ";") && !at(p, "}") && p.pos < p.tokens.len {
                parse_break_value(p);
            }
        } else {
            while p.pos < p.tokens.len && !at(p, ";") && !at(p, "}") { p.pos++; }
        }
        if at(p, ";") { p.pos++; }
        let n = new_node(p, NK_OTHER, start, prev_end(p));
        add_child(p, parent, n);
        return;
    }
    if at(p, "{") {
        let b = parse_block(p);
        add_child(p, parent, b);
        if at(p, ";") { p.pos++; }
        return;
    }
    let before = p.pos;
    var e = parse_expr(p, true);
    if e < 0 { p.pos++; return; }
    if assign_op(cur(p)) {
        let op_start = tok_start(p, p.pos);
        p.pos++;
        let rhs = parse_expr(p, true);
        let end = if rhs >= 0 { p.nodes[rhs].end } else { prev_end(p) };
        let n = new_node(p, NK_BINARY, p.nodes[e].start, end);
        p.nodes[n].a = e;
        p.nodes[n].b = rhs;
        p.nodes[n].c = op_start;
        add_child(p, n, e);
        add_child(p, n, rhs);
        e = n;
    }
    attach(p, parent, e);
    if at(p, ";") { p.pos++; }
    else if p.pos == before { p.pos++; }
}

recursive fn parse_break_value(p: Program&) {
    if p.pos < p.tokens.len && !at(p, "return") {
        let v = parse_expr(p, true);
        if v < 0 { p.pos++; }
    }
}

fn attach(p: Program&, parent: i64, node: i64) {
    if node >= 0 { add_child(p, parent, node); }
}

fn parse_program(p: Program&) {
    p.lines.clear();
    build_lines(p.source, p.bom, p.lines);
    tokenize(p.source, p.bom, p.tokens, p.comments);
    let root_scope = new_scope(p, -1, 0, p.bom);
    p.scope = root_scope;
    let root = new_node(p, NK_ROOT, p.bom, p.source.len);
    p.nodes[root].scope = root_scope;
    p.pos = 0;
    var steps = 0;
    while p.pos < p.tokens.len && steps < 100000 {
        steps++;
        let before = p.pos;
        parse_stmt(p, root);
        if p.pos == before { p.pos++; }
    }
    close_scope(p, root_scope, p.source.len);
}
