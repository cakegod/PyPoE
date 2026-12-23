namespace lint;
import std;
import .lexer;
import .syntax;
import .parser;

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
            if b.kind == BK_IMPLICIT {
                if name != "it" { continue; }
            } else if p.source[b.name_start..b.name_end] != name { continue; }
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
