namespace knowledge;
import std;
import os;
import profiling from "../profiling";
import source from "../source";

// A predicate includes both endpoint kinds. Only @ names can be derived;
// a research rule can never supply an observed column or unify unlike rows.
fn compile_rules(v: View&, db: profiling::Logic&, program: u8[:], bindings: i32[>..]&) -> bool {
    if !db.program(program) { return false; }
    bindings.resize(v.g.relations.len, -1);
    fn kind(name: u8[:]) -> i32 {
        for spec, i in v.specs { if kind_of(spec.name) == name && v.inputs[i].rows >= 0 { return i as i32; } }
        return -1;
    }
    for clause in db.clauses {
        var types: i32[26] = [-1; 26];
        fn typed(variable: i32, table: i32) -> bool {
            if variable >= 0 || table < 0 { return false; }
            let slot = -1 - variable;
            if types[slot] < 0 { types[slot] = table; }
            return types[slot] == table;
        }
        for i in clause.size + 1 {
            let atom = if i == 0 { clause.head } else { db.atoms[clause.start + i - 1] };
            let parts = split(db.symbols[atom.p], '/');
            if parts.len != 3 || parts[1].len == 0 { return false; }
            let left = kind(parts[0]); let right = kind(parts[2]);
            if !typed(atom.a, left) || !typed(atom.b, right) { return false; }
            if parts[1][0] == '@' {
                if parts[1].len < 2 { return false; }
                var defined = false;
                for rule in db.clauses { if rule.head.p == atom.p { defined = true; break; } }
                if !defined { return false; }
            } else {
                if i == 0 { return false; }
                var found = false;
                for r, k in v.g.relations {
                    if r.source != left || r.target != right { continue; }
                    let fields = words(v.specs[left].description);
                    let field, enc, ok = split_once(fields[r.column], ':');
                    if !ok || field != parts[1] { continue; }
                    if found { return false; }
                    bindings[k] = atom.p; found = true;
                }
                if !found { return false; }
            }
        }
    }
    return true;
}
fn proofs(v: View&, program: u8[:], withdrawal: i64) -> u8[>..] {
    var db = profiling::Logic {}; var bindings: i32[>..] = [];
    if !v.compile_rules(db, program, bindings) { abort("unknown or ill-typed rule; use KIND/FIELD/KIND, @derived names and variables"); }
    var out = str(""); var symbols: i32[>..] = []; symbols.resize(v.g.heads.len, -1);
    fn node_symbol(kind: u8[:], node: i32, row: i32) -> i32 {
        if symbols[node] < 0 { symbols[node] = db.symbol(str(kind, ":#", row)); }
        return symbols[node];
    }
    let deps = v.g.dependencies(); var removed: i32 = -1;
    for predicate, k in bindings {
        if predicate < 0 || deps[k].first < 0 { continue; }
        let rel = v.g.relations[k]; let src = kind_of(v.specs[rel.source].name); let dst = kind_of(v.specs[rel.target].name);
        for j in deps[k].first..deps[k].first + deps[k].occurrences {
            let edge = v.g.edges[j]; let a = edge.src - v.g.bases[rel.source]; let b = edge.dst - v.g.bases[rel.target];
            let id = db.tuple(profiling::Triple { predicate, node_symbol(src, edge.src, a), node_symbol(dst, edge.dst, b) });
            db.rows[id].base++; db.rows[id].live = true;
            if j == withdrawal { removed = id; }
            format(out, "edge\t", j, "\t", id, "\t", src, "\t", a, "\t", rel.column, "\t", edge.element, "\t", dst, "\t", b, "\n");
            if out.len > 134217728 { abort("proof output budget"); }
        }
    }
    if withdrawal >= 0 && removed < 0 { abort("withdrawal outside rule inputs"); }
    db.close_rules();
    var initial: bool[>..] = []; for row in db.rows { initial.push(row.live); }
    if removed >= 0 { db.change(removed, -1); }
    var memo: i64[>..] = []; memo.resize(db.rows.len, 0);
    for row, i in db.rows {
        let k = row.key;
        format(out, "tuple\t", i, "\t", db.symbols[k.a], "\t", db.symbols[k.p], "\t", db.symbols[k.b], "\t", row.base, "\t", initial[i], "\t", row.live, "\t", db.count_ways(i as i32, memo, 0), "\n");
        if out.len > 134217728 { abort("proof output budget"); }
    }
    for term, i in db.terms {
        format(out, "and\t", i, "\t", term.head, "\t", term.rule);
        for j in db.clauses[term.rule].size as i64 { format(out, "\t", db.inputs[term.first + j].row); }
        out.push('\n'); if out.len > 134217728 { abort("proof output budget"); }
    }
    format(out, "result\t", db.rows.len, "\t", db.terms.len, "\n"); return out;
}
fn derive(v: View&, h: Header, path: u8[:], withdraw: u8[:]) {
    var program = str(""); let n = read_file(path, 0, 1048577, program);
    let edge, ok = parse_int(withdraw);
    if n <= 0 || n > 1048576 || !ok || edge < -1 { abort("invalid rule file or withdrawal"); }
    let ledger = v.proofs(program, edge);
    var store = Store { v.root };
    let run = store.publish(str("pypoe-research-v1\t", h.generation, "\t", store.publish(program), "\t", edge, "\t", store.publish(ledger)));
    print("experimental\t", run, "\t", edge); write_stdout(ledger);
}
fn recheck(root: u8[:], run: u8[:]) {
    var receipt = str(""); if !read_object(root, run, receipt) { abort("invalid research receipt"); }
    let f = split(receipt, '\t');
    if f.len != 5 || f[0] != "pypoe-research-v1" || !source::valid_sha256(f[1]) { abort("not a research receipt"); }
    let edge, ok = parse_int(f[3]); var program = str(""); var ledger = str("");
    if !ok || edge < -1 || !read_object(root, f[2], program) || program.len > 1048576 || !read_object(root, f[4], ledger) { abort("incomplete research run"); }
    with_generation(root, f[1], true) { v, h =>
        if v.proofs(program, edge)[..] != ledger[..] { abort("proof replay differs"); }
        print("reproduced\t", run, "\t", h.generation, "\t", f[4]);
    };
}
