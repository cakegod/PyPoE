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
