namespace lint;
import std;
import .lexer;
import .syntax;
import .tokens;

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
fn add_pattern_bindings(p: Program&, from_tok: i64, to_tok: i64, kind: i64, vis: i64, decl: i64, type_kind: i64, type_start: i64, type_end: i64, type_id: i64, byref: i64) {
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
            let bi = add_binding(p, k, kind, vis, type_kind, type_start, type_end, decl);
            if bi >= 0 {
                p.bindings[bi].type_id = type_id;
                p.bindings[bi].byref = byref;
            }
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
