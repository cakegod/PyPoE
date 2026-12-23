namespace lint;
import std;
import .lexer;
import .syntax;
import .rules;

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

fn match_unchecked_cast(p: Program&, cast_node: Node, hits: Hit[>..]&) {
    if cast_node.b == 1 { add_hit(p, Id.UncheckedCast, cast_node.a, 2, hits); }
}

// One pass over the shared syntax tree matches all enabled rules. The result
// is sorted once after all rules have contributed findings.
fn match_rules(p: Program&, hits: Hit[>..]&) {
    for n in p.nodes {
        if n.kind == NK_FOR { match_counted_loop(p, n, hits); }
        else if n.kind == NK_INDEX { match_index_len(p, n, hits); }
        else if n.kind == NK_CAST { match_unchecked_cast(p, n, hits); }
    }
    sort_hits(hits);
}
