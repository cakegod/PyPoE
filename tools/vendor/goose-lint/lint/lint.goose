namespace lint;
import std;
import .rules;
import .lexer;
import .syntax;
import .parser;
import .type_parse;
import .type_resolve;
import .type_layout;
import .roots;
import .mutation;
import .expr_facts;
import .matcher;
import .diagnostic;

let directive = "// goose-lint: expect ";

// Only a real line comment can suppress a diagnostic. Consume one finding,
// never a whole file, and report stale or misspelled expectations in place.
fn apply_expectations(raw: u8[:], p: Program&, found: Hit[:], hits: Hit[>..]&) {
    var next = 0;
    let unmet = rule_index(Id.UnmetExpectation);
    for c in p.comments {
        if !c.is_line { continue; }
        let at = c.start;
        let text = raw[at..c.end];
        if !starts_with(text, directive) { continue; }
        let body = trim(raw[at + directive.len..c.end]);
        let id, reason, has_reason = split_once(body, ' ');
        var matched = false;
        while next < found.len && found[next].offset < at {
            let hit = found[next];
            if !matched && hit.line == line_of(p, at) && rules[hit.rule].id == id { matched = true; }
            else { hits.push(hit); }
            next++;
        }
        if !matched {
            hits.push(Hit {
                rule:   unmet,
                line:   line_of(p, at),
                column: column_of(p, at),
                offset: at,
                width:  2,
            });
        }
    }
    while next < found.len {
        hits.push(found[next]);
        next++;
    }
}

// Analyze one source once, then share its facts between all rules. This is
// the only entry point used by the CLI and by the rule tests.
fn scan(raw: u8[:], hits: Hit[>..]&) {
    let bom = if starts_with(raw, "\xef\xbb\xbf") { 3 } else { 0 };
    var p = Program {
        source:        [], bom: bom,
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
    p.source.append(raw);
    parse_source(p);
    prepare_facts(p);
    var found: Hit[>..] = [];
    match_rules(p, found);
    apply_expectations(raw, p, found, hits);
}
