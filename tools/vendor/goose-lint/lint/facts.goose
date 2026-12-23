namespace lint;
import std;
import .lexer;
import .syntax;
import .parser;

fn scope_is_ancestor(p: Program&, ancestor: i64, scope: i64) -> bool {
    var s = scope;
    var steps = 0;
    while s >= 0 && steps < 128 {
        if s == ancestor { return true; }
        s = p.scopes[s].parent;
        steps++;
    }
    return false;
}

fn first_type_word(p: Program&, type_start: i64) -> const u8[:] {
    for t in p.tokens {
        if t.start < type_start { continue; }
        let w = p.source[t.start..t.end];
        if w == "const" || w == "linear" { continue; }
        if letter(w[0]) { return w; }
        return "";
    }
    return "";
}

fn find_alias_resolved(p: Program&, scope: i64, name: const u8[:], type_start: i64) -> i64 {
    var best = -1;
    var steps = 0;
    var s = scope;
    while s >= 0 && steps < 128 {
        for a in p.aliases {
            if a.scope == s && p.source[a.name_start..a.name_end] == name && a.type_start != type_start {
                best = a.resolved;
            }
        }
        if best >= 0 { return best; }
        s = p.scopes[s].parent;
        steps++;
    }
    return -1;
}

fn resolve_aliases(p: Program&) {
    // Resolve named aliases by declaration, never by spelling heuristics.
    var pass = 0;
    while pass < 16 {
        var changed = false;
        for i in 0..p.aliases.len {
            let a = p.aliases[i];
            if a.resolved != TY_CUSTOM { continue; }
            let word = first_type_word(p, a.type_start);
            if word.len == 0 { continue; }
            let resolved = find_alias_resolved(p, a.scope, word, a.type_start);
            if resolved >= 0 && resolved != a.resolved {
                p.aliases[i].resolved = resolved;
                changed = true;
            }
        }
        if !changed { break; }
        pass++;
    }
    for i in 0..p.bindings.len {
        let b = p.bindings[i];
        if b.type_kind != TY_CUSTOM || b.type_start < 0 { continue; }
        let word = first_type_word(p, b.type_start);
        if word.len == 0 { continue; }
        let resolved = find_alias_resolved(p, b.scope, word, b.type_start);
        if resolved >= 0 { p.bindings[i].type_kind = resolved; }
    }
}

fn find_binding_for(p: Program&, name_start: i64, name_end: i64, scope: i64, use: i64) -> i64 {
    let name = p.source[name_start..name_end];
    var s = scope;
    var steps = 0;
    while s >= 0 && steps < 128 {
        var best = -1;
        for i in 0..p.bindings.len {
            let b = p.bindings[i];
            if b.scope != s || b.vis > use { continue; }
            if p.source[b.name_start..b.name_end] != name { continue; }
            best = i;
        }
        if best >= 0 { return best; }
        s = p.scopes[s].parent;
        steps++;
    }
    return -1;
}

fn resolve_names(p: Program&) {
    // Bind every value identifier to its nearest visible declaration. Member
    // fields stay member names, so custom methods cannot be confused with
    // builtins by name.
    for i in 0..p.nodes.len {
        let n = p.nodes[i];
        if n.kind != NK_NAME { continue; }
        p.nodes[i].binding = find_binding_for(p, n.start, n.end, n.scope, n.start);
    }
}

fn parse_source(p: Program&) {
    parse_program(p);
    resolve_aliases(p);
    resolve_names(p);
}

struct SyntaxStats {
    tokens:   i64,
    comments: i64,
    nodes:    i64,
    scopes:   i64,
    bindings: i64,
    names:    i64,
    resolved: i64,
    aliases:  i64,
}
fn inspect(raw: u8[:]) -> SyntaxStats {
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var p = Program {
        source: raw, bom: bom,
        tokens: [], comments: [], lines: [], nodes: [], scopes: [], bindings: [], aliases: [],
        pos:    0, scope: -1,
    };
    parse_source(p);
    var names = 0;
    var resolved = 0;
    for n in p.nodes {
        if n.kind == NK_NAME { names++; if n.binding >= 0 { resolved++; } }
    }
    return SyntaxStats {
        tokens: p.tokens.len, comments: p.comments.len, nodes: p.nodes.len,
        scopes: p.scopes.len, bindings: p.bindings.len, names: names, resolved: resolved, aliases: p.aliases.len,
    };
}

struct Span {
    line:       i64,
    column:     i64,
    end_line:   i64,
    end_column: i64,
    offset:     i64,
    end_offset: i64,
}

// Test hook: return one node's compiler-compatible 1-based line and byte
// columns. end_line/end_column point one past the last byte, matching
// `goose check --diagnostics json`.
fn node_span(raw: u8[:], kind: i64, occurrence: i64) -> Span {
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var p = Program {
        source: raw, bom: bom,
        tokens: [], comments: [], lines: [], nodes: [], scopes: [], bindings: [], aliases: [],
        pos:    0, scope: -1,
    };
    parse_source(p);
    var seen = 0;
    for n in p.nodes {
        if n.kind != kind { continue; }
        if seen == occurrence {
            return Span {
                line:       line_of(p, n.start),
                column:     column_of(p, n.start),
                end_line:   line_of(p, n.end),
                end_column: column_of(p, n.end),
                offset:     n.start, end_offset: n.end,
            };
        }
        seen++;
    }
    return Span { line: 0, column: 0, end_line: 0, end_column: 0, offset: -1, end_offset: -1 };
}
