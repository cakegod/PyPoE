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

// Classify an integer literal by value, as the compiler's lexer does: no
// suffixes exist; decimal or hexadecimal digits above i64.max and up to u64.max
// are u64, all smaller non-negative values are i64. Returns -1 for malformed
// or out-of-range literal text.
fn int_literal_kind(p: Program&, node: i64) -> i64 {
    if node < 0 || node >= p.nodes.len || p.nodes[node].kind != NK_INT { return -1; }
    let raw = node_text(p, node);
    if raw.len == 0 { return -1; }
    var i = 0;
    var base: i64 = 10;
    if raw.len >= 2 && raw[0] == '0' && (raw[1] == 'x' || raw[1] == 'X') {
        base = 16;
        i = 2;
    }
    var digits: i64[>..] = [];
    var last_digit = false;
    while i < raw.len {
        let c = raw[i];
        i++;
        if c == '_' {
            if !last_digit || i >= raw.len { return -1; }
            last_digit = false;
            continue;
        }
        let d = lit_digit(c);
        if d < 0 || d >= base { return -1; }
        digits.push(d);
        last_digit = true;
    }
    if !last_digit || digits.len == 0 { return -1; }
    var first = 0;
    while first < digits.len && digits[first] == 0 { first++; }
    let sig = digits.len - first;
    if sig == 0 { return TK_I64; }
    if base == 16 {
        if sig > 16 { return -1; }
        if sig < 16 { return TK_I64; }
        let lim = "7fffffffffffffff";
        for j in 0..16 {
            let dv = digits[first + j];
            let lv = lit_digit(lim[j]);
            if dv < lv { return TK_I64; }
            if dv > lv { return TK_U64; }
        }
        return TK_I64;
    }
    if sig > 20 { return -1; }
    if sig < 19 { return TK_I64; }
    if sig == 19 {
        let lim = "9223372036854775807";
        for j in 0..19 {
            let dv = digits[first + j];
            let lv = lit_digit(lim[j]);
            if dv < lv { return TK_I64; }
            if dv > lv { return TK_U64; }
        }
        return TK_I64;
    }
    let lim = "18446744073709551615";
    for j in 0..20 {
        let dv = digits[first + j];
        let lv = lit_digit(lim[j]);
        if dv < lv { return TK_U64; }
        if dv > lv { return -1; }
    }
    return TK_U64;
}

// True when a plain decimal/hex integer literal can adapt to an expected
// integer scalar type, as the compiler's CheckValue does for later array
// literal elements (for example 1 after 9223372036854775808 has u64 type).
fn int_literal_adapts_to(p: Program&, node: i64, tid: i64) -> bool {
    if tid < 0 || tid >= p.t_kind.len { return false; }
    if node < 0 || node >= p.nodes.len || p.nodes[node].kind != NK_INT { return false; }
    let lk = int_literal_kind(p, node);
    if lk < 0 { return false; }
    let tk = p.t_kind[tid];
    if tk == TK_U64 { return lk == TK_I64 || lk == TK_U64; }
    if tk == TK_I64 { return lk == TK_I64; }
    if tk != TK_I8 && tk != TK_I16 && tk != TK_I32 && tk != TK_U8 && tk != TK_U16 && tk != TK_U32 { return false; }
    if lk != TK_I64 { return false; }
    let v = int_literal_value(p, node);
    if v < 0 { return false; }
    if tk == TK_I8 { return v <= 127; }
    if tk == TK_I16 { return v <= 32767; }
    if tk == TK_I32 { return v <= 2147483647; }
    if tk == TK_U8 { return v <= 255; }
    if tk == TK_U16 { return v <= 65535; }
    return v <= 4294967295;
}
