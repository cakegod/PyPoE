namespace lint;
import std;
import .syntax;

struct LiteralInfo {
    syntax:  bool,
    fits:    bool,
    nonzero: bool,
    mag:     u64,
    kind:    i64,
}

fn invalid_literal() -> LiteralInfo {
    return LiteralInfo { syntax: false, fits: false, nonzero: false, mag: 0, kind: -1 };
}

fn lit_digit(c: u8) -> i64 {
    if c >= '0' && c <= '9' { return c - '0'; }
    if c >= 'a' && c <= 'f' { return c - 'a' + 10; }
    if c >= 'A' && c <= 'F' { return c - 'A' + 10; }
    return -1;
}

// The single decoder for decimal and hexadecimal integer literals with
// underscores. It checks the compiler's separator rules, records whether the
// magnitude fits u64, and classifies a fitting magnitude as i64 or u64. It
// never parses a leading minus: negation is an operator fact decided by
// eval_node, not a literal property.
fn decode_literal(raw: const u8[:]) -> LiteralInfo {
    if raw.len == 0 { return invalid_literal(); }
    var i = 0;
    var base: u64 = 10;
    if raw.len >= 2 && raw[0] == '0' && (raw[1] == 'x' || raw[1] == 'X') {
        base = 16;
        i = 2;
    }
    let base_i = base as i64;
    let max_u64: u64 = 18446744073709551615;
    let max_i64: u64 = max_u64 >> 1;
    var mag: u64 = 0;
    var fits = true;
    var digits = 0;
    var last_digit = false;
    var nonzero = false;
    while i < raw.len {
        let c = raw[i];
        i++;
        if c == '_' {
            if !last_digit || i >= raw.len { return invalid_literal(); }
            last_digit = false;
            continue;
        }
        let d = lit_digit(c);
        if d < 0 || d >= base_i { return invalid_literal(); }
        digits++;
        last_digit = true;
        if d > 0 { nonzero = true; }
        if fits {
            let du = d as u64;
            if mag > (max_u64 - du) / base { fits = false; }
            else { mag = mag * base + du; }
        }
    }
    if !last_digit || digits == 0 { return invalid_literal(); }
    var kind:    i64 = -1;
    var out_mag: u64 = 0;
    if fits {
        if mag <= max_i64 { kind = TK_I64; }
        else { kind = TK_U64; }
        out_mag = mag;
    }
    return LiteralInfo {
        syntax:  true,
        fits:    fits,
        nonzero: nonzero,
        mag:     out_mag,
        kind:    kind,
    };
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
    let info = decode_literal(node_text(p, operand));
    return info.syntax && info.fits && info.nonzero;
}

// True when a plain decimal/hex integer literal can adapt to an expected
// integer scalar type, as the compiler's CheckValue does for later array
// literal elements (for example 1 after 9223372036854775808 has u64 type).
fn int_literal_adapts_to(p: Program&, node: i64, tid: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len { return false; }
    if node < 0 || node >= p.nodes.len || p.nodes[node].kind != NK_INT { return false; }
    let info = decode_literal(node_text(p, node));
    let lk = info.kind;
    if lk < 0 { return false; }
    let tk = p.t_kind[tid];
    if tk == TK_U64 { return lk == TK_I64 || lk == TK_U64; }
    if tk == TK_I64 { return lk == TK_I64; }
    if tk != TK_I8 && tk != TK_I16 && tk != TK_I32 && tk != TK_U8 && tk != TK_U16 && tk != TK_U32 { return false; }
    if lk != TK_I64 { return false; }
    let v = info.mag as i64;
    if tk == TK_I8 { return v <= 127; }
    if tk == TK_I16 { return v <= 32767; }
    if tk == TK_I32 { return v <= 2147483647; }
    if tk == TK_U8 { return v <= 255; }
    if tk == TK_U16 { return v <= 65535; }
    return v <= 4294967295;
}
