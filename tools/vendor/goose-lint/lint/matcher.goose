namespace lint;
import std;
import .lexer;
import .syntax;
import .rules;
import .literals;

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

fn match_negative_index(p: Program&, index_node: Node, hits: Hit[>..]&) {
    if index_node.b < 0 || index_node.b >= p.nodes.len { return; }
    if !negative_literal_node(p, index_node.b) { return; }
    let neg = p.nodes[index_node.b];
    add_hit(p, Id.NegativeIndex, neg.start, neg.end - neg.start, hits);
}

fn match_reversed_slice(p: Program&, slice_node: Node, hits: Hit[>..]&) {
    if slice_node.b < 0 || slice_node.c < 0 { return; }
    if slice_node.b >= p.nodes.len || slice_node.c >= p.nodes.len { return; }
    let lo = p.nodes[slice_node.b];
    let hi = p.nodes[slice_node.c];
    if lo.kind != NK_INT || hi.kind != NK_INT { return; }
    let lo_value = int_literal_value(p, slice_node.b);
    let hi_value = int_literal_value(p, slice_node.c);
    if lo_value < 0 || hi_value < 0 || lo_value <= hi_value { return; }
    let width = hi.end - lo.start;
    if width <= 0 { return; }
    add_hit(p, Id.ReversedSlice, lo.start, width, hits);
}

fn match_negative_slice(p: Program&, slice_node: Node, hits: Hit[>..]&) {
    var bad = -1;
    if slice_node.b >= 0 && slice_node.b < p.nodes.len && negative_literal_node(p, slice_node.b) { bad = slice_node.b; }
    else if slice_node.c >= 0 && slice_node.c < p.nodes.len && negative_literal_node(p, slice_node.c) { bad = slice_node.c; }
    if bad < 0 { return; }
    let bound = p.nodes[bad];
    add_hit(p, Id.NegativeSlice, bound.start, bound.end - bound.start, hits);
}

fn match_self_assignment(p: Program&, node: Node, hits: Hit[>..]&) {
    if node.a < 0 || node.b < 0 || node.c < 0 { return; }
    if node.a >= p.nodes.len || node.b >= p.nodes.len { return; }
    let left = p.nodes[node.a];
    let right = p.nodes[node.b];
    if left.kind != NK_NAME || right.kind != NK_NAME { return; }
    if node.c >= p.source.len || p.source[node.c] != '=' { return; }
    if node.c + 1 < p.source.len && p.source[node.c + 1] == '=' { return; }
    if p.source[left.start..left.end] != p.source[right.start..right.end] { return; }
    if left.binding != right.binding { return; }
    if left.binding >= 0 {
        if left.binding >= p.bindings.len { return; }
        let b = p.bindings[left.binding];
        if b.kind == BK_PARAM { /* var parameters are local names */ }
        else if b.kind == BK_VAR && b.scope >= 0 && b.scope < p.scopes.len && p.scopes[b.scope].kind == 1 {}
        else { return; }
    }
    add_hit(p, Id.SelfAssignment, node.start, node.end - node.start, hits);
}

fn match_unchecked_cast(p: Program&, cast_node: Node, hits: Hit[>..]&) {
    if cast_node.b == 1 { add_hit(p, Id.UncheckedCast, cast_node.a, 2, hits); }
}

// One pass over the shared syntax tree matches all enabled rules. The result
// is sorted once after all rules have contributed findings.
fn match_rules(p: Program&, hits: Hit[>..]&) {
    for n in p.nodes {
        if n.kind == NK_FOR { match_counted_loop(p, n, hits); }
        else if n.kind == NK_INDEX {
            match_index_len(p, n, hits);
            if n.b >= 0 && n.b < p.nodes.len && p.nodes[n.b].kind == NK_UNARY { match_negative_index(p, n, hits); }
        } else if n.kind == NK_SLICE {
            var lo_kind = NK_UNKNOWN;
            var hi_kind = NK_UNKNOWN;
            if n.b >= 0 && n.b < p.nodes.len { lo_kind = p.nodes[n.b].kind; }
            if n.c >= 0 && n.c < p.nodes.len { hi_kind = p.nodes[n.c].kind; }
            if lo_kind == NK_INT && hi_kind == NK_INT { match_reversed_slice(p, n, hits); }
            if lo_kind == NK_UNARY || hi_kind == NK_UNARY { match_negative_slice(p, n, hits); }
        } else if n.kind == NK_CAST { match_unchecked_cast(p, n, hits); }
        else if n.kind == NK_BINARY {
            if n.a >= 0 && n.b >= 0 && n.c >= 0 && n.c < p.source.len && p.source[n.c] == '=' {
                if (n.c + 1 >= p.source.len || p.source[n.c + 1] != '=')
                    && n.a < p.nodes.len && n.b < p.nodes.len
                    && p.nodes[n.a].kind == NK_NAME && p.nodes[n.b].kind == NK_NAME {
                    match_self_assignment(p, n, hits);
                }
            }
        }
    }
    sort_hits(hits);
}
