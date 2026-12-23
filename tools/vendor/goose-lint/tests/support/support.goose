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

fn inspect(raw: u8[:]) -> SyntaxStats {
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var p = lint::Program {
        source: raw, bom: bom,
        tokens: [], comments: [], lines: [], nodes: [], scopes: [], bindings: [], aliases: [],
        pos:    0, scope: -1,
    };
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
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var p = lint::Program {
        source: raw, bom: bom,
        tokens: [], comments: [], lines: [], nodes: [], scopes: [], bindings: [], aliases: [],
        pos:    0, scope: -1,
    };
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
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var p = lint::Program {
        source: raw, bom: bom,
        tokens: [], comments: [], lines: [], nodes: [], scopes: [], bindings: [], aliases: [],
        pos:    0, scope: -1,
    };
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
