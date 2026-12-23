namespace lint;
import std;
import .syntax;

fn lit_digit(c: u8) -> i64 {
    if c >= '0' && c <= '9' { return c - '0'; }
    if c >= 'a' && c <= 'f' { return c - 'a' + 10; }
    if c >= 'A' && c <= 'F' { return c - 'A' + 10; }
    return -1;
}

// Decode a decimal or hexadecimal integer literal. Returns -1 when the token
// is not an integer literal or its value does not fit non-negative i64; such
// values are skipped conservatively by the constant-bound rules.
fn int_literal_value(p: Program&, node: i64) -> i64 {
    if node < 0 || node >= p.nodes.len || p.nodes[node].kind != NK_INT { return -1; }
    let raw = node_text(p, node);
    if raw.len == 0 { return -1; }
    var i = 0;
    var base: i64 = 10;
    if raw.len >= 2 && raw[0] == '0' && (raw[1] == 'x' || raw[1] == 'X') {
        base = 16;
        i = 2;
    }
    var value: i64 = 0;
    var digits = 0;
    while i < raw.len {
        let c = raw[i];
        i++;
        if c == '_' { continue; }
        let d = lit_digit(c);
        if d < 0 || d >= base { return -1; }
        if value > (9223372036854775807 - d) / base { return -1; }
        value = value * base + d;
        digits++;
    }
    if digits == 0 { return -1; }
    return value;
}

// True for a syntactic integer literal with at least one nonzero digit.
// This accepts -9223372036854775808 (i64.min) even though its magnitude does
// not fit a non-negative i64. Zero literals return false.
fn literal_nonzero(p: Program&, node: i64) -> bool {
    if node < 0 || node >= p.nodes.len || p.nodes[node].kind != NK_INT { return false; }
    let raw = node_text(p, node);
    if raw.len == 0 { return false; }
    var i = 0;
    var base: i64 = 10;
    if raw.len >= 2 && raw[0] == '0' && (raw[1] == 'x' || raw[1] == 'X') {
        base = 16;
        i = 2;
    }
    var digits = 0;
    var nonzero = false;
    while i < raw.len {
        let c = raw[i];
        i++;
        if c == '_' { continue; }
        let d = lit_digit(c);
        if d < 0 || d >= base { return false; }
        digits++;
        if d > 0 { nonzero = true; }
    }
    return digits > 0 && nonzero;
}

// True only for a unary minus directly on a nonzero integer literal, such as
// -1, - 2, -0x10, or i64.min. Zero (-0) and expressions are not negative literals.
fn negative_literal_node(p: Program&, node: i64) -> bool {
    if node < 0 || node >= p.nodes.len { return false; }
    if p.nodes[node].kind != NK_UNARY || p.nodes[node].a < 0 || p.nodes[node].a >= p.nodes.len { return false; }
    let op_start = p.nodes[node].b;
    if op_start < 0 || op_start >= p.source.len || p.nodes[node].start != op_start || p.source[op_start] != '-' { return false; }
    let operand = p.nodes[node].a;
    if p.nodes[operand].kind != NK_INT { return false; }
    return literal_nonzero(p, operand);
}
