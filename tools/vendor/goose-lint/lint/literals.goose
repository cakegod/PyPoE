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

// True only for a unary minus directly on a nonzero integer literal, such as
// -1, - 2, or -0x10. Zero (-0) and expressions are not negative literals.
fn negative_literal_node(p: Program&, node: i64) -> bool {
    if node < 0 || node >= p.nodes.len { return false; }
    let n = p.nodes[node];
    if n.kind != NK_UNARY || n.a < 0 || n.a >= p.nodes.len { return false; }
    if n.b < 0 || n.b >= p.source.len || n.start != n.b || p.source[n.b] != '-' { return false; }
    if p.nodes[n.a].kind != NK_INT { return false; }
    return int_literal_value(p, n.a) > 0;
}
