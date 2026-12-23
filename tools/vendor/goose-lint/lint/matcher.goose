namespace lint;
import std;
import .lexer;
import .syntax;
import .rules;
import .literals;
import .type_parse;
import .type_layout;
import .expr_facts;
import .roots;

fn add_hit(p: Program&, code: Id, offset: i64, width: i64, hits: Hit[>..]&) {
    let idx = rule_index(code);
    if idx < 0 { return; }
    hits.push(Hit {
        rule:   idx,
        line:   line_of(p, offset),
        column: column_of(p, offset),
        offset: offset,
        width:  width,
    });
}

fn sort_hits(hits: Hit[>..]&) {
    // Stable insertion sort keeps matching deterministic: source order first,
    // rule declaration order breaks a tie.
    var i = 1;
    while i < hits.len {
        let item = hits[i];
        var j = i;
        while j > 0 && (hits[j - 1].offset > item.offset || (hits[j - 1].offset == item.offset && hits[j - 1].rule > item.rule)) {
            hits[j] = hits[j - 1];
            j--;
        }
        hits[j] = item;
        i++;
    }
}

fn member_field_is(p: Program&, member: Node, text: const u8[:]) -> bool {
    if member.kind != NK_MEMBER || member.b < 0 || member.c < member.b { return false; }
    return p.source[member.b..member.c] == text;
}

fn match_counted_loop(p: Program&, for_node: Node, hits: Hit[>..]&) {
    if for_node.a < 0 || for_node.b < 0 || for_node.c < 0 { return; }
    if for_node.a >= p.nodes.len || for_node.b >= p.nodes.len || for_node.c >= p.nodes.len { return; }
    let pat = p.nodes[for_node.a];
    if pat.kind != NK_PAT_NAME { return; }
    let range = p.nodes[for_node.b];
    if range.kind != NK_RANGE || range.a < 0 || range.b < 0 { return; }
    if range.a >= p.nodes.len || range.b >= p.nodes.len { return; }
    let low = p.nodes[range.a];
    let high = p.nodes[range.b];
    if low.kind != NK_INT || node_text(p, range.a) != "0" { return; }
    if !member_field_is(p, high, "len") { return; }
    if high.a < 0 || high.a >= p.nodes.len { return; }
    if p.nodes[high.a].kind != NK_NAME { return; }
    let body = p.nodes[for_node.c];
    if body.kind != NK_BLOCK { return; }
    add_hit(p, Id.CountedLoop, for_node.start, 3, hits);
}

fn match_index_len(p: Program&, index_node: Node, hits: Hit[>..]&) {
    if index_node.a < 0 || index_node.b < 0 || index_node.c < 0 { return; }
    if index_node.a >= p.nodes.len || index_node.b >= p.nodes.len { return; }
    let base = p.nodes[index_node.a];
    let index = p.nodes[index_node.b];
    if base.kind != NK_NAME || !member_field_is(p, index, "len") { return; }
    if index.a < 0 || index.a >= p.nodes.len { return; }
    let owner = p.nodes[index.a];
    if owner.kind != NK_NAME { return; }
    if p.source[base.start..base.end] != p.source[owner.start..owner.end] { return; }
    // Scope bindings make the two operands the same declaration, not merely
    // the same spelling in different nested scopes. Unresolved names in a
    // fragment share -1 and still match, preserving standalone use.
    if base.binding != owner.binding { return; }
    add_hit(p, Id.IndexLen, index_node.c, 1, hits);
}

fn match_negative_index(p: Program&, index_idx: i64, hits: Hit[>..]&) {
    if index_idx < 0 || index_idx >= p.nodes.len { return; }
    let operand = p.nodes[index_idx].b;
    if operand < 0 || operand >= p.nodes.len { return; }
    if !negative_literal_node(p, operand) { return; }
    add_hit(p, Id.NegativeIndex, p.nodes[operand].start, p.nodes[operand].end - p.nodes[operand].start, hits);
}

fn match_reversed_slice(p: Program&, slice_idx: i64, hits: Hit[>..]&) {
    if slice_idx < 0 || slice_idx >= p.nodes.len { return; }
    let lo_idx = p.nodes[slice_idx].b;
    let hi_idx = p.nodes[slice_idx].c;
    if lo_idx < 0 || hi_idx < 0 || lo_idx >= p.nodes.len || hi_idx >= p.nodes.len { return; }
    if p.nodes[lo_idx].kind != NK_INT || p.nodes[hi_idx].kind != NK_INT { return; }
    let lo_info = decode_literal(node_text(p, lo_idx));
    let hi_info = decode_literal(node_text(p, hi_idx));
    let lo_value = if lo_info.kind == TK_I64 { lo_info.mag as i64 } else { -1 };
    let hi_value = if hi_info.kind == TK_I64 { hi_info.mag as i64 } else { -1 };
    if lo_value < 0 || hi_value < 0 || lo_value <= hi_value { return; }
    let lo_start = p.nodes[lo_idx].start;
    let width = p.nodes[hi_idx].end - lo_start;
    if width <= 0 { return; }
    add_hit(p, Id.ReversedSlice, lo_start, width, hits);
}

fn match_negative_slice(p: Program&, slice_idx: i64, hits: Hit[>..]&) {
    if slice_idx < 0 || slice_idx >= p.nodes.len { return; }
    var bad = -1;
    let lo_idx = p.nodes[slice_idx].b;
    let hi_idx = p.nodes[slice_idx].c;
    if lo_idx >= 0 && lo_idx < p.nodes.len && negative_literal_node(p, lo_idx) { bad = lo_idx; }
    else if hi_idx >= 0 && hi_idx < p.nodes.len && negative_literal_node(p, hi_idx) { bad = hi_idx; }
    if bad < 0 { return; }
    add_hit(p, Id.NegativeSlice, p.nodes[bad].start, p.nodes[bad].end - p.nodes[bad].start, hits);
}

fn match_self_assignment(p: Program&, node_idx: i64, hits: Hit[>..]&) {
    if node_idx < 0 || node_idx >= p.nodes.len { return; }
    let a = p.nodes[node_idx].a;
    let b_idx = p.nodes[node_idx].b;
    let op = p.nodes[node_idx].c;
    if a < 0 || b_idx < 0 || op < 0 { return; }
    if a >= p.nodes.len || b_idx >= p.nodes.len { return; }
    if op >= p.source.len || p.source[op] != '=' { return; }
    if op + 1 < p.source.len && p.source[op + 1] == '=' { return; }
    if p.nodes[a].kind != NK_NAME || p.nodes[b_idx].kind != NK_NAME { return; }
    let ls = p.nodes[a].start;
    let le = p.nodes[a].end;
    let rs = p.nodes[b_idx].start;
    let re = p.nodes[b_idx].end;
    if p.source[ls..le] != p.source[rs..re] { return; }
    let binding = p.nodes[a].binding;
    if binding != p.nodes[b_idx].binding { return; }
    if binding >= 0 {
        if binding >= p.bindings.len { return; }
        let b = p.bindings[binding];
        if b.kind == BK_PARAM { /* var parameters are local names */ }
        else if b.kind == BK_VAR && b.scope >= 0 && b.scope < p.scopes.len && p.scopes[b.scope].kind == SK_BLOCK {}
        else { return; }
    }
    add_hit(p, Id.SelfAssignment, p.nodes[node_idx].start, p.nodes[node_idx].end - p.nodes[node_idx].start, hits);
}

fn match_unchecked_cast(p: Program&, cast_node: Node, hits: Hit[>..]&) {
    if cast_node.b == 1 { add_hit(p, Id.UncheckedCast, cast_node.a, 2, hits); }
}

fn loop_binding_for(p: Program&, pat: i64) -> i64 {
    for b, bi in p.bindings {
        if b.kind == BK_LOOP && b.decl == pat { return bi; }
    }
    return -1;
}

fn body_has_keyword(p: Program&, start: i64, end: i64) -> bool {
    for t in p.tokens {
        if t.start < start { continue; }
        if t.start >= end { break; }
        let w = p.source[t.start..t.end];
        if w == "break" || w == "continue" || w == "return" { return true; }
        if w == "const" { return true; }
    }
    return false;
}

// Push-loop-to-append fires only on facts that are all known. Any unknown
// element, kind, writability, root or alias fact leaves the loop silent.
fn match_push_loop(p: Program&, for_idx: i64, hits: Hit[>..]&) {
    if for_idx < 0 || for_idx >= p.nodes.len { return; }
    let f = p.nodes[for_idx];
    let pat = f.a;
    let iter = f.b;
    let body = f.c;
    if pat < 0 || iter < 0 || body < 0 { return; }
    if pat >= p.nodes.len || iter >= p.nodes.len || body >= p.nodes.len { return; }
    if p.nodes[pat].kind != NK_PAT_NAME { return; }
    if p.nodes[iter].kind == NK_RANGE { return; }
    if p.nodes[body].kind != NK_BLOCK { return; }
    let stmt = p.nodes[body].first;
    if stmt < 0 || stmt >= p.nodes.len { return; }
    if p.nodes[stmt].next >= 0 { return; }
    if p.nodes[stmt].parent != body { return; }
    if p.nodes[stmt].kind != NK_CALL { return; }
    let callee = p.nodes[stmt].a;
    if callee < 0 || callee >= p.nodes.len { return; }
    if p.nodes[callee].kind != NK_MEMBER { return; }
    if p.nodes[callee].b < 0 || p.nodes[callee].c <= p.nodes[callee].b || p.nodes[callee].c > p.source.len { return; }
    if p.source[p.nodes[callee].b..p.nodes[callee].c] != "push" { return; }
    let recv = p.nodes[callee].a;
    if recv < 0 || recv >= p.nodes.len { return; }
    if p.nodes[stmt].first != callee { return; }
    let arg = p.nodes[callee].next;
    if arg < 0 || arg >= p.nodes.len { return; }
    if p.nodes[arg].next >= 0 { return; }
    if p.nodes[arg].kind != NK_NAME { return; }
    if body_has_keyword(p, f.start, p.nodes[body].end) { return; }
    let loop_bi = loop_binding_for(p, pat);
    if loop_bi < 0 { return; }
    if p.nodes[arg].binding != loop_bi { return; }
    // Demand-driven facts: evaluate only the expressions this candidate rule
    // asks about. Everything else keeps its initialized unknown state.
    eval_node(p, recv, 0);
    eval_node(p, iter, 0);
    eval_node(p, arg, 0);
    // Destination shape: writable grow-only or grow-shrink array through a
    // direct array/slice or plain reference. Limited, fixed, variable and
    // slice receivers are not covered by the rewrite's success guarantee.
    let out_ak = p.f_akind[recv];
    if out_ak != AK_GROW && out_ak != AK_GROWSHRINK { return; }
    let out_mask = p.f_mask[recv];
    if (out_mask & BR_GROWABLE) == 0 { return; }
    if p.f_writable[recv] != FV_YES { return; }
    // Source shape: direct array/slice or plain reference known to be iterable.
    let src_ak = p.f_akind[iter];
    if src_ak == AK_UNKNOWN || src_ak == AK_NONE || src_ak == AK_VAR { return; }
    if p.f_mask[iter] == 0 { return; }
    // Exact element type equality, fixed-size by-value loop binding, and no
    // linear or self-relative element contents. Unknown stays silent.
    let out_elem = p.f_elem[recv];
    let src_elem = p.f_elem[iter];
    let arg_type = p.f_type[arg];
    if out_elem < 0 || src_elem < 0 || arg_type < 0 { return; }
    if p.f_elem_linear[recv] != FV_NO || p.f_elem_relref[recv] != FV_NO { return; }
    if p.f_elem_linear[iter] != FV_NO || p.f_elem_relref[iter] != FV_NO { return; }
    if type_equal(p, out_elem, src_elem, 0) != FV_YES { return; }
    if type_equal(p, out_elem, arg_type, 0) != FV_YES { return; }
    if type_is_fixed_class(p, out_elem) != FV_YES { return; }
    if type_size(p, out_elem, 0) < 0 { return; }
    let loop_type = binding_type(p, loop_bi, 0);
    if loop_type < 0 || type_equal(p, out_elem, loop_type, 0) != FV_YES { return; }
    // Storage-root non-aliasing: both roots known and provably separate.
    let out_root = p.f_root[recv];
    let src_root = p.f_root[iter];
    if out_root < 0 || src_root < 0 { return; }
    if roots_alias(p, out_root, src_root) != ALIAS_NO { return; }
    add_hit(p, Id.PushLoopAppend, f.start, 3, hits);
}

// One pass over the shared syntax tree matches all enabled rules. The result
// is sorted once after all rules have contributed findings.
fn match_rules(p: Program&, hits: Hit[>..]&) {
    for n, ni in p.nodes {
        if n.kind == NK_FOR {
            match_counted_loop(p, n, hits);
            match_push_loop(p, ni, hits);
        }
        else if n.kind == NK_INDEX {
            match_index_len(p, n, hits);
            match_negative_index(p, ni, hits);
        } else if n.kind == NK_SLICE {
            match_reversed_slice(p, ni, hits);
            match_negative_slice(p, ni, hits);
        } else if n.kind == NK_CAST { match_unchecked_cast(p, n, hits); }
        else if n.kind == NK_BINARY { match_self_assignment(p, ni, hits); }
    }
    sort_hits(hits);
}
