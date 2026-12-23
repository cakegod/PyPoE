namespace lint;
import std;
import .lexer;

// Node kinds. The tree is flat and indexed: every node owns a byte span and a
// scope; links keep the tree and its ordered children. Rule-specific fields
// (a, b, c) point at semantic children so matching never rescans tokens.
let NK_ROOT = 0;
let NK_BLOCK = 1;
let NK_FOR = 2;
let NK_WHILE = 3;
let NK_IF = 4;
let NK_MATCH = 5;
let NK_FN = 6;
let NK_STRUCT = 7;
let NK_ENUM = 8;
let NK_TYPEALIAS = 9;
let NK_LET = 10;
let NK_RETURN = 11;
let NK_IMPORT = 13;
let NK_EXTERN = 14;
let NK_OTHER = 15;
let NK_LOOP = 16;
let NK_GUARD = 17;
let NK_DEFER = 18;
let NK_ARM = 19;
let NK_FIELD = 20;
let NK_PARAM = 21;

let NK_NAME = 30;
let NK_INT = 31;
let NK_FLOAT = 32;
let NK_STRING = 33;
let NK_CHAR = 34;
let NK_BOOL = 35;
let NK_NULL = 36;
let NK_SELF = 37;
let NK_ARRAY = 40;
let NK_ARRAY_REP = 41;
let NK_STRUCT_LIT = 42;
let NK_CALL = 43;
let NK_INDEX = 44;
let NK_SLICE = 45;
let NK_MEMBER = 46;
let NK_PATH = 47;
let NK_UNARY = 48;
let NK_BINARY = 49;
let NK_CAST = 50;
let NK_RANGE = 51;
let NK_PAREN = 52;
let NK_UNKNOWN = 53;
let NK_TYPE = 70;
let NK_PAT = 75;
let NK_PAT_NAME = 76;

// Scope kinds.
let SK_ROOT = 0;
let SK_BLOCK = 1;
let SK_FN = 2;
let SK_LOOP = 3;
let SK_MATCH = 4;
let SK_ARM = 5;
let SK_STRUCT = 6;
let SK_ENUM = 7;

// Binding kinds.
let BK_LET = 0;
let BK_VAR = 1;
let BK_CONST = 2;
let BK_PARAM = 3;
let BK_LOOP = 4;
let BK_FN = 5;
let BK_STRUCT = 6;
let BK_ENUM = 7;
let BK_FIELD = 8;
let BK_TYPE = 9;
let BK_PATTERN = 10;
let BK_LAMBDA = 11;
let BK_IMPLICIT = 12;

// Syntactic type classes. These are observed from declarations, never guessed
// from identifier spelling. CUSTOM means a named type whose declaration or
// alias resolution is still open.
let TY_UNKNOWN = 0;
let TY_SCALAR = 1;
let TY_ARRAY = 2;
let TY_SLICE = 3;
let TY_REF = 4;
let TY_FN = 5;
let TY_CUSTOM = 6;

struct Node {
    kind:    i64,
    start:   i64, end: i64,
    parent:  i64, first: i64, last: i64, next: i64,
    scope:   i64, a: i64, b: i64, c: i64,
    binding: i64,
}
struct Scope { parent: i64, start: i64, end: i64, depth: i64, kind: i64 }
struct Binding {
    name_start: i64, name_end: i64,
    scope:      i64, kind: i64,
    vis:        i64, decl: i64,
    type_kind:  i64, type_start: i64, type_end: i64,
}
struct AliasDecl { name_start: i64, name_end: i64, scope: i64, type_start: i64, type_end: i64, kind: i64, resolved: i64 }

root struct Program {
    source:   const u8[:],
    bom:      i64,
    tokens:   Token[>..],
    comments: Comment[>..],
    lines:    i64[>..],
    nodes:    Node[>..],
    scopes:   Scope[>..],
    bindings: Binding[>..],
    aliases:  AliasDecl[>..],
    pos:      i64,
    scope:    i64,
}

fn scope_depth(p: Program&, scope: i64) -> i64 {
    if scope < 0 || scope >= p.scopes.len { return 0; }
    return p.scopes[scope].depth;
}

fn new_scope(p: Program&, parent: i64, kind: i64, start: i64) -> i64 {
    let idx = p.scopes.len;
    let depth = if parent >= 0 { p.scopes[parent].depth + 1 } else { 0 };
    p.scopes.push(Scope { parent: parent, start: start, end: start, depth: depth, kind: kind });
    return idx;
}

fn close_scope(p: Program&, scope: i64, end: i64) {
    if scope >= 0 && scope < p.scopes.len { p.scopes[scope].end = end; }
}

fn new_node(p: Program&, kind: i64, start: i64, end: i64) -> i64 {
    let idx = p.nodes.len;
    p.nodes.push(Node {
        kind:   kind, start: start, end: end,
        parent: -1, first: -1, last: -1, next: -1,
        scope:  p.scope, a: -1, b: -1, c: -1, binding: -1,
    });
    return idx;
}

fn add_child(p: Program&, parent: i64, child: i64) {
    if parent < 0 || child < 0 { return; }
    p.nodes[child].parent = parent;
    let last = p.nodes[parent].last;
    if last < 0 { p.nodes[parent].first = child; }
    else { p.nodes[last].next = child; }
    p.nodes[parent].last = child;
}

fn extend_node(p: Program&, node: i64, end: i64) {
    if node >= 0 && end > p.nodes[node].end { p.nodes[node].end = end; }
}

fn node_text(p: Program&, node: i64) -> const u8[:] {
    if node < 0 || node >= p.nodes.len { return ""; }
    let n = p.nodes[node];
    return p.source[n.start..n.end];
}

fn add_binding(p: Program&, name_idx: i64, kind: i64, vis: i64, type_kind: i64, type_start: i64, type_end: i64, decl: i64) -> i64 {
    if name_idx < 0 || name_idx >= p.tokens.len { return -1; }
    let t = p.tokens[name_idx];
    let idx = p.bindings.len;
    p.bindings.push(Binding {
        name_start: t.start, name_end: t.end,
        scope:      p.scope, kind: kind, vis: vis, decl: decl,
        type_kind:  type_kind, type_start: type_start, type_end: type_end,
    });
    return idx;
}

fn add_implicit_binding(p: Program&, scope: i64, vis: i64, decl: i64) -> i64 {
    let idx = p.bindings.len;
    p.bindings.push(Binding {
        name_start: vis, name_end: vis,
        scope:      scope, kind: BK_IMPLICIT, vis: vis, decl: decl,
        type_kind:  TY_UNKNOWN, type_start: -1, type_end: -1,
    });
    return idx;
}

// compiler-span facts: line starts are exact raw byte offsets, so location
// conversion agrees with the compiler's 1-based line and byte column model.
fn line_index(p: Program&, offset: i64) -> i64 {
    if p.lines.len == 0 { return 0; }
    var lo = 0;
    var hi = p.lines.len;
    while lo + 1 < hi {
        let mid = lo + (hi - lo) / 2;
        if p.lines[mid] <= offset { lo = mid; } else { hi = mid; }
    }
    return lo;
}
fn line_of(p: Program&, offset: i64) -> i64 { return line_index(p, offset) + 1; }
fn column_of(p: Program&, offset: i64) -> i64 {
    let idx = line_index(p, offset);
    if idx < 0 || idx >= p.lines.len { return 1; }
    return offset - p.lines[idx] + 1;
}
