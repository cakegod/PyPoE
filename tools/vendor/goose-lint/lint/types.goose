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
