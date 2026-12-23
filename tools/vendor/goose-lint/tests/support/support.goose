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

// Each test owns its own Program: a root struct is a local or global value,
// so it cannot be returned by value or safely shared through one global.
// Tests declare `var p = lint::Program {};` and call this helper to bind the
// source and clear the analysis arrays when reusing a program.
fn init_program(p: lint::Program&, raw: const u8[:]) {
    p.source = raw;
    p.bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    p.pos = 0;
    p.scope = -1;
    p.tokens.clear();
    p.comments.clear();
    p.lines.clear();
    p.nodes.clear();
    p.scopes.clear();
    p.bindings.clear();
    p.aliases.clear();
    p.t_kind.clear();
    p.t_elem.clear();
    p.t_akind.clear();
    p.t_cap.clear();
    p.t_lenstore.clear();
    p.t_decl.clear();
    p.t_scope.clear();
    p.t_use.clear();
    p.t_name_start.clear();
    p.t_name_end.clear();
    p.t_flags.clear();
    p.t_pool_start.clear();
    p.t_pool_end.clear();
    p.t_args_start.clear();
    p.t_args_len.clear();
    p.t_args.clear();
    p.t_size.clear();
    p.t_linear.clear();
    p.t_relref.clear();
    p.f_type.clear();
    p.f_elem.clear();
    p.f_akind.clear();
    p.f_cap.clear();
    p.f_mask.clear();
    p.f_writable.clear();
    p.f_elem_linear.clear();
    p.f_elem_relref.clear();
    p.f_root.clear();
    p.f_bce.clear();
    p.f_done.clear();
    p.b_type.clear();
    p.b_root.clear();
    p.b_mut.clear();
    p.r_base.clear();
    p.r_parent.clear();
    p.r_field.clear();
    p.r_kind.clear();
    p.r_scope.clear();
}

fn inspect(raw: u8[:]) -> SyntaxStats {
    var p = lint::Program {};
    init_program(p, raw);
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
    var p = lint::Program {};
    init_program(p, raw);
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
    var p = lint::Program {};
    init_program(p, raw);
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
    var p = lint::Program {};
    init_program(p, raw);
    lint::parse_source(p);
    for n in p.nodes {
        if n.kind == lint::NK_FOR && n.c >= 0 {
            return lint::body_has_keyword(p, n.start, p.nodes[n.c].end);
        }
    }
    return false;
}
