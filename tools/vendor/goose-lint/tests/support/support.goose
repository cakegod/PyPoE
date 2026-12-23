namespace support;
import std;
import lint from "../../lint";

struct Span {
    line:       i64,
    column:     i64,
    end_line:   i64,
    end_column: i64,
    offset:     i64,
    end_offset: i64,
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

var test_program = lint::Program {
    source:        [],
    bom:           0,
    tokens:        [], comments: [], lines: [], nodes: [], scopes: [], bindings: [], aliases: [],
    pos:           0, scope: -1,
    t_kind:        [], t_elem: [], t_akind: [], t_cap: [], t_lenstore: [], t_decl: [], t_scope: [], t_use: [],
    t_name_start:  [], t_name_end: [], t_flags: [], t_pool_start: [], t_pool_end: [],
    t_args_start:  [], t_args_len: [], t_args: [],
    t_size:        [], t_linear: [], t_relref: [],
    f_type:        [], f_elem: [], f_akind: [], f_cap: [], f_mask: [], f_writable: [],
    f_elem_linear: [], f_elem_relref: [], f_root: [], f_bce: [], f_done: [],
    b_type:        [], b_root: [], b_mut: [],
    r_base:        [], r_parent: [], r_field: [], r_kind: [], r_scope: [],
};

// One Program shape shared by all tests; each call resets it to an empty
// program over `raw`. Tests use one program at a time.
fn new_program(raw: const u8[:]) -> lint::Program& {
    test_program.source.clear();
    test_program.source.append(raw);
    test_program.bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    test_program.pos = 0;
    test_program.scope = -1;
    test_program.tokens.clear();
    test_program.comments.clear();
    test_program.lines.clear();
    test_program.nodes.clear();
    test_program.scopes.clear();
    test_program.bindings.clear();
    test_program.aliases.clear();
    test_program.t_kind.clear();
    test_program.t_elem.clear();
    test_program.t_akind.clear();
    test_program.t_cap.clear();
    test_program.t_lenstore.clear();
    test_program.t_decl.clear();
    test_program.t_scope.clear();
    test_program.t_use.clear();
    test_program.t_name_start.clear();
    test_program.t_name_end.clear();
    test_program.t_flags.clear();
    test_program.t_pool_start.clear();
    test_program.t_pool_end.clear();
    test_program.t_args_start.clear();
    test_program.t_args_len.clear();
    test_program.t_args.clear();
    test_program.t_size.clear();
    test_program.t_linear.clear();
    test_program.t_relref.clear();
    test_program.f_type.clear();
    test_program.f_elem.clear();
    test_program.f_akind.clear();
    test_program.f_cap.clear();
    test_program.f_mask.clear();
    test_program.f_writable.clear();
    test_program.f_elem_linear.clear();
    test_program.f_elem_relref.clear();
    test_program.f_root.clear();
    test_program.f_bce.clear();
    test_program.f_done.clear();
    test_program.b_type.clear();
    test_program.b_root.clear();
    test_program.b_mut.clear();
    test_program.r_base.clear();
    test_program.r_parent.clear();
    test_program.r_field.clear();
    test_program.r_kind.clear();
    test_program.r_scope.clear();
    return test_program;
}

fn inspect(raw: u8[:]) -> SyntaxStats {
    var p = new_program(raw);
    lint::parse_source(p);
    var names = 0;
    var resolved = 0;
    for n in p.nodes {
        if n.kind == lint::NK_NAME { names++; if n.binding >= 0 { resolved++; } }
    }
    return SyntaxStats {
        tokens: p.tokens.len, comments: p.comments.len, nodes: p.nodes.len,
        scopes: p.scopes.len, bindings: p.bindings.len, names: names, resolved: resolved, aliases: p.aliases.len,
    };
}

// Return one node's compiler-compatible 1-based line and byte columns.
// end_line/end_column point one past the last byte, matching
// `goose check --diagnostics json`.
fn node_span(raw: u8[:], kind: i64, occurrence: i64) -> Span {
    var p = new_program(raw);
    lint::parse_source(p);
    var seen = 0;
    for n in p.nodes {
        if n.kind != kind { continue; }
        if seen == occurrence {
            return Span {
                line:       lint::line_of(p, n.start),
                column:     lint::column_of(p, n.start),
                end_line:   lint::line_of(p, n.end),
                end_column: lint::column_of(p, n.end),
                offset:     n.start, end_offset: n.end,
            };
        }
        seen++;
    }
    return Span { line: 0, column: 0, end_line: 0, end_column: 0, offset: -1, end_offset: -1 };
}

// Return one declaration binding's 1-based line and byte columns.
fn binding_span(raw: u8[:], name: u8[:], occurrence: i64) -> Span {
    var p = new_program(raw);
    lint::parse_source(p);
    var seen = 0;
    for b in p.bindings {
        if b.kind == lint::BK_IMPLICIT { continue; }
        if p.source[b.name_start..b.name_end] != name { continue; }
        if seen == occurrence {
            return Span {
                line:       lint::line_of(p, b.name_start),
                column:     lint::column_of(p, b.name_start),
                end_line:   lint::line_of(p, b.name_end),
                end_column: lint::column_of(p, b.name_end),
                offset:     b.name_start, end_offset: b.name_end,
            };
        }
        seen++;
    }
    return Span { line: 0, column: 0, end_line: 0, end_column: 0, offset: -1, end_offset: -1 };
}

// Return whether the first for-loop body contains a jump or single-definition
// keyword, using the production matcher's keyword guard.
fn for_body_has_keyword(raw: u8[:]) -> bool {
    var p = new_program(raw);
    lint::parse_source(p);
    for n in p.nodes {
        if n.kind == lint::NK_FOR && n.c >= 0 {
            return lint::body_has_keyword(p, n.start, p.nodes[n.c].end);
        }
    }
    return false;
}
