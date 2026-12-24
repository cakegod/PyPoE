import lint from "../vendor/goose-lint/lint";
import std;
import scan from "./core";
import testing from "../vendor/goose-test/testing";

fn test_counts_real_branches_and_separates_nested_functions(t: Test&) {
    var r = scan::Report {};
    scan::inspect(r, "f", "\xef\xbb\xbffn f(x: i64) {\n/* if {} */ let s = \"while for {}\";\n if x > 0 && x < 5 { for i in x { print(i); } } else if x < 0 { return; }\n fn g() { return; }\n}");
    t.equal(r.functions.len, 2);
    for f in r.functions {
        if f.name == "g" { t.equal(f.statements, 1); t.equal(f.cyclomatic, 1); }
        else { t.equal(f.name, "f"); t.equal(f.first, 1); t.equal(f.last, 5);
            t.equal(f.statements, 6); t.equal(f.cyclomatic, 5); t.equal(f.nesting, 2); t.equal(f.cognitive, 5); }
    }
}

fn test_clones_require_exact_literals_callees_and_consistent_local_identity(t: Test&) {
    var r = scan::Report {};
    let a = "fn one(x:i64) { let a=x+1; save(a); emit(a,x); }";
    scan::inspect(r, "a", a); scan::inspect(r, "b", "fn two(x:i64) { /* trivia */ let a=x+1; save(a); emit(a,x); }");
    scan::inspect(r, "c", "fn three(y:i64) { let b=y+1; save(b); emit(b,y); }");
    scan::inspect(r, "d", "fn f(y:i64) { let b=y+2; save(b); emit(b,y); }");
    scan::inspect(r, "e", "fn f(y:i64) { let b=y+1; erase(b); emit(b,y); }");
    scan::inspect(r, "f", "fn f(y:i64) { let b=y+1; save(b); emit(y,b); }");
    let groups = scan::ranked_clones(r);
    t.equal(groups.len, 2);
    var exact = 0; var normalized = 0;
    for g in groups { if g.normalized { normalized = g.count; } else { exact = g.count; } }
    t.equal(exact, 2); t.equal(normalized, 3);
}

fn test_sliding_statements_find_clones_inside_otherwise_different_functions(t: Test&) {
    var r = scan::Report {};
    scan::inspect(r, "a", "fn f(x:i64) { a(); first(x); second(x); third(x); fourth(x); b(); }");
    scan::inspect(r, "b", "fn g(x:i64) { z(); first(x); second(x); third(x); fourth(x); h(); }");
    let groups = scan::ranked_clones(r); t.equal(groups.len, 1); t.equal(groups[0].count, 2);
}

fn test_normalization_preserves_parameter_order_type_and_member_names(t: Test&) {
    var r = scan::Report {};
    scan::inspect(r, "a", "fn f(x:i64, y:i64) { save(x,y); trace(x,y); emit(x.field); }");
    scan::inspect(r, "b", "fn f(a:i64, b:i64) { save(b,a); trace(b,a); emit(b.field); }");
    scan::inspect(r, "c", "fn f(a:f32, b:i64) { save(a,b); trace(a,b); emit(a.field); }");
    scan::inspect(r, "d", "fn f(a:i64, b:i64) { save(a,b); trace(a,b); emit(a.other); }");
    t.equal(scan::ranked_clones(r).len, 0);
}

fn test_short_cases_and_non_executable_declarations_do_not_inflate_results(t: Test&) {
    var r = scan::Report {};
    scan::inspect(r, "x", "extern fn only(); fn real() { /* fn not_a_function() {} */ return; }");
    t.equal(r.functions.len, 1); t.equal(r.functions[0].name, "real"); t.equal(r.functions[0].statements, 1);
    t.equal(scan::ranked_clones(r).len, 0);
}

fn test_match_and_loop_measure_branching_without_inventing_paths(t: Test&) {
    var r = scan::Report {};
    scan::inspect(r, "f", "fn choose(value:i64) { match value { 0 => { return; }, 1 => { return; }, _ => { loop { break; } }, } }");
    let f = r.functions[0]; t.equal(f.cyclomatic, 3); t.equal(f.nesting, 2); t.equal(f.cognitive, 3);
}

fn test_repeated_windows_in_one_region_are_not_distinct_copies(t: Test&) {
    var r = scan::Report {};
    scan::inspect(r, "one", "fn same(x:i64) { keep(x); keep(x); keep(x); keep(x); keep(x); }");
    t.equal(scan::ranked_clones(r).len, 0);
}

fn test_ranked_sample_does_not_repeat_the_same_locations(t: Test&) {
    var r = scan::Report {};
    for path in ["a", "b"] { scan::inspect(r, path, "fn work(x:i64) { one(x); two(x); three(x); four(x); five(x); }"); }
    let raw = scan::ranked_clones(r); t.equal(raw.len, 3);
    var displayed: scan::Group[>..] = [];
    for g in raw { if !scan::represented(r, g, displayed) { displayed.push(g); } }
    t.equal(displayed.len, 1); t.equal(displayed[0].tokens, 24);
}
