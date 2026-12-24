namespace scan;
import std;
import dictionary;
import lint from "../../vendor/goose-lint/lint";

struct Function {
    name:       const u8[:], path: const u8[:], first: i64, last: i64,
    statements: i64 = 0, cyclomatic: i64 = 1, cognitive: i64 = 0, nesting: i64 = 0,
}
struct Site { path: i64, first: i64, col: i64, last: i64, endcol: i64, next: i64 = -1, prev: i64 = -1 }
struct Group { normalized: bool, tokens: i64, first: i64, tail: i64, count: i64 = 1, diverse: bool = false, original: i64 = -1 }
root struct Report {
    bytes: u8[>..]                      = [], functions: Function[>..] = [], sites: Site[>..] = [], groups: Group[>..] = [],
    keys:  dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {}, filenames: const u8[:][>..] = [],
}
fn store(r: Report&, s: u8[:]) -> const u8[:] {
    let n = r.bytes.len; r.bytes.append(s); return r.bytes[n..];
}
fn token_at(p: lint::Program&, offset: i64) -> i64 {
    var lo = 0; var hi = p.tokens.len;
    while lo < hi { let m = (lo + hi) / 2; if p.tokens[m].start < offset { lo = m + 1; } else { hi = m; } }
    return lo;
}
fn overlaps(a: Site, b: Site) -> bool {
    return a.path == b.path && (a.last > b.first || (a.last == b.first && a.endcol >= b.col))
        && (b.last > a.first || (b.last == a.first && b.endcol >= a.col));
}
fn enter(r: Report&, key: u8[:], site: Site, norm: bool, tokens: i64, original: i64) -> i64 {
    let known = r.keys.get(key);
    if known {
        let n = known; let prev = r.groups[n].tail;
        // Walking backwards stays within the current file, including nested
        // blocks visited out of source order. Overlapping sites are one copy.
        var prior = prev;
        while prior >= 0 && r.sites[prior].path == site.path {
            let at = r.sites[prior];
            if overlaps(at, site) { return n; }
            prior = at.prev;
        }
        r.sites[prev].next = r.sites.len; r.groups[n].tail = r.sites.len; r.groups[n].count++;
        if r.groups[n].original != original { r.groups[n].diverse = true; }
        r.sites.push(site); r.sites[r.sites.len - 1].prev = prev; return n;
    }
    let code = r.groups.len; let saved = store(r, key); r.keys.insert(saved, code);
    r.groups.push(Group { normalized: norm, tokens: tokens, first: r.sites.len, tail: r.sites.len, original: original }); r.sites.push(site);
    return code;
}
fn rank_order(a: Group, b: Group) -> bool {
    let x = a.tokens * (a.count - 1); let y = b.tokens * (b.count - 1);
    if x != y { return x > y; }
    if a.tokens != b.tokens { return a.tokens > b.tokens; }
    return a.first < b.first;
}
fn ranked_clones(r: Report&) -> Group[>..] {
    var out: Group[>..] = [];
    for g in r.groups { if g.count > 1 && (!g.normalized || g.diverse) { out.push(g); } }
    sort(out) { a, b => rank_order(a, b) }; return out;
}

// Sampling is a display decision, not a claim that overlapping groups are
// equivalent. --top 0 exposes all raw candidates and their precise bounds.
fn represented(r: Report&, candidate: Group, shown: Group[:]) -> bool {
    for prior in shown {
        var all = true; var at = candidate.first;
        while at >= 0 {
            var match_site = false; var other = prior.first;
            while other >= 0 {
                if overlaps(r.sites[at], r.sites[other]) { match_site = true; break; }
                other = r.sites[other].next;
            }
            if !match_site { all = false; break; }
            at = r.sites[at].next;
        }
        if all { return true; }
    }
    return false;
}
// Candidate signatures are length-framed tokens, not hashes: unequal bytes
// never merge. Only parser-resolved declarations/uses of locals and arguments
// may be renamed. Literals, fields, imported/global names and callees stay exact.
fn preserved(p: lint::Program&, ti: i64, id: i64, start: i64) -> bool {
    if id < 0 { return true; }
    let b = p.bindings[id];
    return lint::tok_is(p, ti + 1, "(") || lint::tok_is(p, ti - 1, ".") || lint::tok_is(p, ti - 1, "::")
        || (b.kind != lint::BK_PARAM && b.name_start < start);
}
fn param_slot(p: lint::Program&, id: i64) -> i64 {
    let own = p.bindings[id]; var at = id - 1; var pos = 0;
    while at >= 0 && p.bindings[at].scope == own.scope { if p.bindings[at].kind == lint::BK_PARAM { pos++; } at--; }
    return pos;
}
fn candidate(r: Report&, p: lint::Program&, path: i64, bound: i64[:], start: i64, end: i64) {
    let a = token_at(p, start); let b = token_at(p, end);
    if b - a < 16 { return; }
    var raw = str("E"); var norm = str("N"); var ids = dictionary<i64, i64> {};
    var serial = 0;
    for ti in a..b {
        let v = lint::tok_text(p, ti); format(raw, v.len, ":", v);
        let id = bound[ti];
        if preserved(p, ti, id, start) { format(norm, v.len, ":", v); }
        else {
            let saved = ids.get(id); var n = serial;
            if saved { n = saved; } else { ids.insert(id, n); serial++; }
            let bind = p.bindings[id];
            if bind.kind == lint::BK_PARAM { n = param_slot(p, id); }
            format(norm, "#", bind.kind, "/", n, "{");
            if bind.type_start >= 0 && bind.type_end > bind.type_start {
                for q in token_at(p, bind.type_start)..token_at(p, bind.type_end) {
                    let token = lint::tok_text(p, q); format(norm, token.len, ":", token);
                }
            }
            norm.push('}');
        }
    }
    let last = max(start, end - 1);
    let at = Site { path, lint::line_of(p, start), lint::column_of(p, start), lint::line_of(p, last), lint::column_of(p, last) };
    let original = enter(r, raw, at, false, b - a, -1); enter(r, norm, at, true, b - a, original);
}
fn local_id(p: lint::Program&, id: i64) -> bool {
    if id < 0 || id >= p.bindings.len { return false; }
    let b = p.bindings[id];
    return p.scopes[b.scope].kind != lint::SK_ROOT && (b.kind == lint::BK_LET || b.kind == lint::BK_VAR || b.kind == lint::BK_CONST ||
          b.kind == lint::BK_PARAM || b.kind == lint::BK_LOOP || b.kind == lint::BK_PATTERN || b.kind == lint::BK_LAMBDA);
}
fn decl(kind: i64) -> bool {
    return kind == lint::NK_FN || kind == lint::NK_STRUCT || kind == lint::NK_ENUM || kind == lint::NK_TYPEALIAS || kind == lint::NK_EXTERN || kind == lint::NK_IMPORT;
}
fn sequence(r: Report&, p: lint::Program&, path: i64, bound: i64[:], nodes: i64[:]) {
    if nodes.len == 0 { return; }
    candidate(r, p, path, bound, p.nodes[nodes[0]].start, p.nodes[nodes[nodes.len - 1]].end);
    if nodes.len > 4 { for i in nodes.len - 3 { candidate(r, p, path, bound, p.nodes[nodes[i]].start, p.nodes[nodes[i + 3]].end); } }
}
recursive fn walk(r: Report&, p: lint::Program&, f: Function&, bound: i64[:], idx: i64, depth: i64) {
    let n = p.nodes[idx]; let k = n.kind; if decl(k) { return; }
    if k == lint::NK_BLOCK {
        var siblings: i64[>..] = [];
        var ch = n.first;
        while ch >= 0 {
            let child = p.nodes[ch];
            if decl(child.kind) || child.kind == lint::NK_BLOCK {
                sequence(r, p, r.filenames.len - 1, bound, siblings); siblings.clear();
            } else { siblings.push(ch); f.statements++; }
            ch = child.next;
        }
        sequence(r, p, r.filenames.len - 1, bound, siblings);
    }
    let branch = k == lint::NK_IF || k == lint::NK_FOR || k == lint::NK_WHILE || k == lint::NK_GUARD;
    let control = branch || k == lint::NK_MATCH || k == lint::NK_LOOP;
    let elseif = k == lint::NK_IF && n.parent >= 0 && p.nodes[n.parent].kind == lint::NK_IF && p.nodes[n.parent].c == idx;
    if elseif { f.statements++; }
    let here = if elseif { max(0, depth - 1) } else { depth };
    if branch { f.cyclomatic++; }
    if k == lint::NK_MATCH {
        var arms = 0; var a = n.first; while a >= 0 { if p.nodes[a].kind == lint::NK_ARM { arms++; } a = p.nodes[a].next; }
        f.cyclomatic += max(0, arms - 1);
    }
    if k == lint::NK_BINARY && n.c >= 0 {
        let op = lint::tok_text(p, token_at(p, n.c));
        if op == "&&" || op == "||" { f.cyclomatic++; f.cognitive++; }
    }
    if control { f.cognitive += 1 + here; f.nesting = max(f.nesting, here + 1); }
    var child = n.first;
    while child >= 0 { walk(r, p, f, bound, child, here + (if control { 1 } else { 0 })); child = p.nodes[child].next; }
}
fn inspect(r: Report&, path: u8[:], data: const u8[:]) {
    var p = lint::Program {}; p.source = data; p.bom = if starts_with(data, "\xef\xbb\xbf") { 3 } else { 0 }; lint::parse_source(p);
    let filename = store(r, path); r.filenames.push(filename);
    var bound: i64[>..] = []; bound.resize(p.tokens.len, -1);
    for b, id in p.bindings { if local_id(p, id) { let j = token_at(p, b.name_start); if j < bound.len { bound[j] = id; } } }
    for n in p.nodes { if n.kind == lint::NK_NAME && local_id(p, n.binding) {
        let j = token_at(p, n.start); if j < bound.len { bound[j] = n.binding; }
    } }
    for n in p.nodes {
        if n.kind != lint::NK_FN || n.b < 0 { continue; }
        var f = Function { name: store(r, lint::tok_text(p, n.a)), path: filename, first: lint::line_of(p, n.start), last: lint::line_of(p, max(n.start, n.end - 1)) };
        walk(r, p, f, bound, n.b, 0); r.functions.push(f);
    }
}
