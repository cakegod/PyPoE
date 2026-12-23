import lint from "../lint";
import support from "./support";
import std;

fn expect(source: u8[:], ids: u8[:]) {
    var hits: lint::Hit[>..] = [];
    lint::scan(source, hits);
    var actual: u8[>..] = [];
    for hit, i in hits {
        if i > 0 { actual.push(' '); }
        actual.append(lint::rules[hit.rule].id);
    }
    if actual != ids { abort(str(source, ": expected [", ids, "], got [", actual, "]")); }
}
fn main() {
    for rule in lint::rules { expect(rule.before, rule.id); expect(rule.after, ""); }
    expect("n as! u8; // goose-lint: expect unchecked-cast -- intentional", "");
    expect("n as! u8; // goose-lint: expect typo", "unchecked-cast unmet-expectation");
    expect("n as! u8; m as! u8; // goose-lint: expect unchecked-cast", "unchecked-cast");
    expect("n as! u8;\n// goose-lint: expect unchecked-cast", "unchecked-cast unmet-expectation");
    expect("n as! u8; \"// goose-lint: expect unchecked-cast\"", "unchecked-cast");
    expect("xs[xs.len]", "index-len");
    expect("let a = xs[xs.len]; return xs[xs.len];", "index-len index-len");
    expect("print(xs[..xs.len]); print(other[xs.len]); print(xs[xs.len - 1]); print(f.xs[xs.len]);", "");
    expect("var result: xs[xs.len]; type Names = xs[xs.len]; fn f(a: xs[xs.len]) {}", "");
    expect("let y = 1 + xs[xs.len];", "index-len");
    expect("fn f() { let xs = [1, 2]; { let xs = [3]; print(xs[xs.len]); } }", "index-len");
    expect("struct C { n: i64 } fn len(c: C) -> i64 { return c.n; } fn main() { let c = C { 2 }; for i in 0..c.len() { print(i); } print(c.len()); }", "");
    expect("fn f<T>(xs: T[:]) -> T { return xs[xs.len - 1]; }", "");
    expect("type Arr = i64[4]; fn f(xs: Arr) { var t: Arr[xs.len]; for i in xs.len { print(i); } }", "");
    expect("let y = n as! Foo<T[T.len]>;", "unchecked-cast");
    expect("let y = n as Foo<T[T.len]>;", "");
    expect("let y = n as! i64 < other > zero;", "unchecked-cast");
    expect("let a = n as! u8; let b = (n as! u16) + 1; let xs = [n as! u8]; if n as! u8 > 0 {}", "unchecked-cast unchecked-cast unchecked-cast unchecked-cast");
    expect("let a = n as u8; let b = (n as u16) + 1; // n as! u8\nlet s = \"n as! u8\"; let r = \"\"\"n as! u8\"\"\"; /* n as! u8 */", "");
    expect("fn each<F>(f: F) { f(1); } fn main() { let xs = [1]; each() { print(xs[xs.len]); }; match 1 { 1 => print(xs[xs.len]), _ => {} } }", "index-len index-len");
    expect("for i in 0..rows.len - 1 {} for i in 1..rows.len {}", "");
    expect("// print(xs[xs.len])\r\n/* x /* as! */ n as! u8 */", "");
    expect("\"quote \\\" n as! u8\"; '\\''; \"\"\"\nprint(xs[xs.len]);\n\"\"\"", "");
    expect("print(xs[ /* unfinished", "");
    var hits: lint::Hit[>..] = [];
    lint::scan("\xef\xbb\xbf// abc\r\n  for i in 0..items.len {}", hits);
    if hits.len != 1 || hits[0].line != 2 || hits[0].column != 3 { abort("location"); }
    hits.clear();
    lint::scan("const for i in 0..items.len {}", hits);
    if hits.len != 1 || hits[0].column != 7 { abort("const for location"); }
    hits.clear();
    lint::scan("let s = \"é\"; xs[xs.len];", hits);
    if hits.len != 1 || hits[0].line != 1 || hits[0].column != 17 { abort("byte column"); }
    expect("fn f<T: Foo<Bar>>(items: i64[:], n: u64) { for i in 0..items.len { print(i); } let x = n as! u8; let xs = [1]; print(xs[xs.len], x); }", "counted-loop unchecked-cast index-len");
    expect("fn f<T: Foo<Bar<Baz>>>() { xs[xs.len] }", "index-len");
    expect("fn f<T: Foo<Bar>, U: Baz<Qux>>(xs: T[:]) { print(xs[xs.len]); }", "index-len");
    expect("fn f<T: Foo<Bar>>(xs: T[:]) { for i in xs.len { print(xs[i - 1]); } if xs.len > 0 { print(xs[xs.len - 1]); } let x = 7 as u8; print(x); }", "");
    expect("xs[-1]", "negative-index");
    expect("xs[-42]; xs[-0x2]; xs[-1_0]; xs[- 7]; xs[-9223372036854775808];", "negative-index negative-index negative-index negative-index negative-index");
    expect("xs[-0]; xs[-0x0]; xs[0]; xs[xs.len - 1]; let n = 1; xs[n]; let offset = -2; xs[-offset]; xs[-1 + 1]; xs[(-1 + 2)];", "");
    expect("xs[-1]; // xs[-1]\nlet s = \"xs[-1]\"; let r = \"\"\"xs[-1]\"\"\"; /* xs[-1] */", "negative-index");
    expect("// xs[-1]\n/* outer /* xs[-1] */ */\nlet s = \"xs[-1]\"; let r = \"\"\"\nxs[-1]\n\"\"\";", "");
    expect("xs[3..1]", "reversed-slice");
    expect("xs[3..1]; xs[0x3..0x1]; xs[2_0..1_0]; xs[0..0];", "reversed-slice reversed-slice reversed-slice");
    expect("xs[1..3]; xs[3..3]; xs[1..1]; xs[1_0..2_0]; xs[..]; xs[..3]; xs[3..]; xs[n..m]; xs[3..1 + 0]; xs[1 + 0..3]; xs[-1..-3];", "negative-slice");
    expect("xs[3..1]; // xs[3..1]\nlet s = \"xs[3..1]\"; let r = \"\"\"xs[3..1]\"\"\"; /* xs[3..1] */", "reversed-slice");
    expect("// xs[3..1]\nlet s = \"xs[3..1]\"; let r = \"\"\"\nxs[3..1]\n\"\"\"; /* outer /* xs[3..1] */ */", "");
    expect("xs[-1..]; xs[..-1]; xs[-2..-1]; xs[..-0x1]; xs[-1..-3]; xs[..-9223372036854775808]; xs[-9223372036854775808..];", "negative-slice negative-slice negative-slice negative-slice negative-slice negative-slice negative-slice");
    expect("xs[..^1]; xs[^1..]; xs[..-0]; xs[..0]; xs[0..xs.len - 1]; xs[..xs.len - 1]; xs[-1 + 1..3]; let offset = -2; xs[..-offset]; xs[-offset..3]; xs[n..m];", "");
    expect("xs[..-1]; // xs[..-1]\nlet s = \"xs[..-1]\"; let r = \"\"\"xs[..-1]\"\"\"; /* xs[..-1] */", "negative-slice");
    expect("// xs[..-1]\n/* outer /* xs[..-1] */ */\nlet s = \"xs[..-1]\"; let r = \"\"\"\nxs[..-1]\n\"\"\";", "");
    expect("{ var x = 1; x = x; }", "self-assignment");
    expect("x = x;", "self-assignment");
    expect("{ var x = 1; x = x; x = x; var y = 2; y = y; }", "self-assignment self-assignment self-assignment");
    expect("{ var x = 1; var y = 2; x = y; x += x; x = x + 1; x = f(x); }", "");
    expect("var g = 1; g = g;", "");
    expect("var x = 1; fn f() { x = x; }", "");
    expect("var x = 1; fn f() { var x = 2; x = x; }", "self-assignment");
    expect("struct B { v: i64 } fn f() { var b = B { v: 1 }; b.v = b.v; var xs = [1]; xs[0] = xs[0]; }", "");
    expect("x = y; x = x + 1; x += x; x = f(x); \"x = x\"; // x = x\n/* outer /* x = x */ */", "");
    expect("{ var x = 1; x = x; } // x = x\nlet s = \"x = x\"; let r = \"\"\"x = x\"\"\"; /* x = x */", "self-assignment");
    let qual = support::inspect("struct Hdr { magic: u8[4], pad, size: u32, let kind: u8, const name: u8[..8], pad 4, tail: u8 }\n");
    if qual.bindings != 6 || qual.names != 0 { abort(str("struct qualifiers: ", qual.bindings, " ", qual.names)); }
    let hof = support::inspect("fn each<F>(f: F) { f(1); }\nfn main() { let xs = [1]; each(1) { print(xs[0], it); }; }\n");
    if hof.bindings != 6 || hof.names != 5 || hof.resolved != 4 { abort(str("hof facts: ", hof.bindings, " ", hof.names, "/", hof.resolved)); }
    let ns = support::inspect("struct alpha::Thing { n: i64 }\nenum alpha::Choice { A, B(i64) }\ntype alpha::Alias = Thing;\nfn alpha::run(t: Thing) { let a: Alias = t; }\n");
    if ns.bindings != 9 || ns.names < 1 || ns.names != ns.resolved { abort(str("namespaced facts: ", ns.bindings, " ", ns.names, "/", ns.resolved)); }
    let facts = support::inspect("type Numbers = i64[4];\nfn main() {\n    let xs: Numbers = [1, 2, 3, 4];\n    for i in xs.len {\n        let ys = [i];\n        { let z = ys[ys.len - 1]; print(z, xs[i]); }\n    }\n}\n");
    let number = support::node_span("fn main() {\n    let x: u8 = 300;\n}\n", lint::NK_INT, 0);
    if number.line != 2 || number.column != 17 || number.end_line != 2 || number.end_column != 20 { abort("integer span"); }
    let literal = support::node_span("fn main() {\n    let xs: i64 = \"no\";\n}\n", lint::NK_STRING, 0);
    if literal.line != 2 || literal.column != 19 || literal.end_line != 2 || literal.end_column != 23 { abort("string span"); }
    let decl = support::binding_span("fn helper(x: i64) -> i64 { return x; }\nfn main() { let value = 1; print(value); }\n", "value", 0);
    if decl.line != 2 || decl.column != 17 || decl.end_line != 2 || decl.end_column != 22 { abort(str("binding span: ", decl.line, " ", decl.column, " ", decl.end_line, " ", decl.end_column)); }
    if facts.aliases != 1 || facts.scopes < 5 || facts.bindings < 6 || facts.names < 5 || facts.resolved < 4 {
        abort(str("syntax facts: ", facts.tokens, " ", facts.nodes, " ", facts.scopes, " ", facts.bindings, " ", facts.names, "/", facts.resolved, " ", facts.aliases));
    }
    // Direct body guard: each keyword alone must reject the loop body; the
    // keyword must be inside the span (a keyword after the loop does not count).
    if !support::for_body_has_keyword("fn f(xs: i64[2]) { var out: i64[>..] = []; for x in xs { out.push(x); break; } }") { abort("body guard: break"); }
    if !support::for_body_has_keyword("fn f(xs: i64[2]) { var out: i64[>..] = []; for x in xs { out.push(x); continue; } }") { abort("body guard: continue"); }
    if !support::for_body_has_keyword("fn f(xs: i64[2]) { var out: i64[>..] = []; for x in xs { out.push(x); return; } }") { abort("body guard: return"); }
    if !support::for_body_has_keyword("fn f(xs: i64[2]) { var out: i64[>..] = []; for x in xs { out.push(x); const y = 1; } }") { abort("body guard: const"); }
    if support::for_body_has_keyword("fn f(xs: i64[2]) { var out: i64[>..] = []; for x in xs { out.push(x); } return; }") { abort("body guard: keyword outside loop body"); }
    // Keyword guard rejection: body is one bare push call and all other facts
    // hold, but the iterable slice bound contains `const`.
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs[(0 as const i64)..] { out.push(x); } } // keyword guard: const in slice bound", "");
    // Push-loop-to-append: positives per covered destination kind.
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); } }", "push-loop-append");
    expect("fn f() { var out: u64[>..] = []; let xs = [9223372036854775808]; for x in xs { out.push(x); } } // large unsigned literal source has u64 element type", "push-loop-append");
    expect("fn f() { var out: u64[>..] = []; let xs = [9223372036854775808, 1]; for x in xs { out.push(x); } } // u64 destination: compiler accepts source u64 array", "push-loop-append");
    expect("fn f() { var out: i64[>..] = [1, 2]; let xs: i64[..4] = out; for x in xs { out.push(x); } } // static limited array copy from grow array has fresh root", "push-loop-append");
    expect("fn f() { var out: i64[>..<] = []; let xs = [1, 2]; for x in xs { out.push(x); } }", "push-loop-append");
    expect("root struct S { out: i64[>..], xs: i64[>..] } fn f(s: S&) { for x in s.xs { s.out.push(x); } }", "push-loop-append");
    expect("fn f(out: i64[>..]&) { let xs = [1, 2]; for x in xs { out.push(x); } }", "push-loop-append");
    // Near-misses: every comment names the fact that keeps the rule silent.
    expect("fn f() { var out: i64[>..] = []; for x in out { out.push(x); } } // same array: out and xs share a root", "");
    expect("fn f() { var out: i64[>..] = []; let ys = out; for x in ys { out.push(x); } } // alias binding: ys keeps out root", "");
    expect("fn f() { var out: i64[>..] = []; let ys = out[..]; for x in ys { out.push(x); } } // let ys = out[..]: slice binding keeps out root", "");
    expect("struct I { a: i64[2] } struct H { many: I[:] } fn f(h: H&) { var out: i64[>..] = []; for x in h.many[0].a { out.push(x); } } // source root unknown through a slice: destination and source are not proven non-alias", "");
    expect("root struct S { out: i64[>..], xs: i64[>..] } fn f(a: S&, b: S&) { for x in b.xs { a.out.push(x); } } // two root parameters: a and b may be the same owner", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for &x in xs { out.push(x); } } // for &x: loop variable is not a plain name binding", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); print(x); } } // second statement: body does not have exactly one statement", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); break; } } // second statement is break: body is not exactly one statement", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); continue; } } // second statement is continue: body is not exactly one statement", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { if x > 0 { out.push(x); return; } } } // body is an if, not a bare push call", "");
    expect("fn f() { var out: i64[>..] = []; let xs: i8[2] = [1, 2]; for x in xs { out.push(x); } } // implicit i8 to i64 adaptation: element types differ", "");
    expect("fn f() { var out: (linear i64)[>..] = []; var xs: (linear i64)[>..] = []; for x in xs { out.push(x); } } // linear elements: element type holds linear values (compiler also rejects the borrowed push)", "");
    expect("struct R { r: i64&<u32> } fn f() { var out: R[>..] = []; var xs: R[>..] = []; for x in xs { out.push(x); } } // self-relative elements: element type holds self-relative references (compiler also requires &x for them)", "");
    expect("fn make() -> i64[>..] { var a: i64[>..] = []; return a; } fn f() { let out = make(); let xs = [1, 2]; for x in xs { out.push(x); } } // out from a call: kind, writability and root are unknown", "");
    expect("fn f(xs) { var out: i64[>..] = []; for x in xs { out.push(x); } } // xs a parameter of unknown kind: source shape is unknown", "");
    expect("fn f() { var out: i64[..8] = [1, 2]; let xs = [1, 2]; for x in xs { out.push(x); } } // limited destination: append capacity failure guarantee differs", "");
    expect("fn f() { var out: i64[2] = [1, 2]; let xs = [1, 2]; for x in xs { out.push(x); } } // fixed destination: destination kind is not covered (compiler has no push on fixed arrays)", "");
    expect("fn f() { let xs: i64[2] = [1, 2]; let out: i64[:] = xs[..]; for x in xs { out.push(x); } } // slice destination: destination kind is not growable (compiler has no push on slices)", "");
    expect("fn f(out: const i64[>..]&) { let xs = [1, 2]; for x in xs { out.push(x); } } // out is const: destination is not writable", "");
    expect("fn f(out: i64[>..]&, xs: i64[>..]&) { for x in xs { out.push(x); } } // two parameters: roots may alias", "");
    expect("fn f() { var out: i64[>..] = []; let cap = out; fn nested() { for x in cap { out.push(x); } } } // captured alias: cap keeps the out root", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { let r = out.push(x); } } // result used: body is not a bare push call", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(1); } } // argument is not the loop variable name", "");
    expect("fn f() { var out: i64[>..] = []; let x = 1; let xs = [1, 2]; for y in xs { out.push(x); } } // argument name is not bound to this loop variable", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x + 1); } } // argument is an expression, not a plain loop-variable name", "");
    expect("fn f() { var out: i64[>..] = []; for x in 0..2 { out.push(x); } } // range iterable is not a collection", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.append(x); } } // callee is not push", "");
    expect("fn f(r: i64[2]&?) { var out: i64[>..] = []; for x in r { out.push(x); } } // optional reference has mask 0 and is not an iterable collection", "");

    // Known-true positives per precondition. If any required fact turns
    // unknown by mistake, the expected finding disappears and this fails.
    expect("fn f() { let out: i64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); } } // dest grow local let is writable", "push-loop-append");
    expect("fn f(xs: (const u8[:])[2]&) { var out: (const u8[:])[>..] = []; for x in xs { out.push(x); } } // repo destination (const u8[:])[>..] with const slice element", "push-loop-append");
    expect("fn f(xs: const u8[:][2]&) { var out: const u8[:][>..] = []; for x in xs { out.push(x); } } // repo destination const u8[:][>..] with const slice element", "push-loop-append");
    expect("fn f(data_dir: u8[:]) { var argv: (const u8[:])[>..] = []; let xs: (const u8[:])[2] = [data_dir[..], data_dir[..]]; for x in xs { argv.push(x); } } // tables restore shape: argv of const slices from a fixed array", "push-loop-append");
    expect("root struct S { out: i64[>..] = [], xs: i64[>..] = [] } fn f() { var s = S {}; let xs = [1, 2]; for x in xs { s.out.push(x); } } // dest grow root-struct field on local owner", "push-loop-append");
    expect("root struct S { out: i64[>..<] } fn f(s: S&) { let xs = [1, 2]; for x in xs { s.out.push(x); } } // dest grow-shrink root-struct field on parameter", "push-loop-append");
    expect("fn f(out: i64[>..<]&) { let xs = [1, 2]; for x in xs { out.push(x); } } // dest grow-shrink plain reference parameter", "push-loop-append");
    expect("fn f() { var out: i64[>..] = []; let r = &out; let xs = [1, 2]; for x in xs { r.push(x); } } // dest local plain reference keeps out root", "push-loop-append");
    expect("fn f() { var out: i64[>..] = []; let r .= out; let xs = [1, 2]; for x in xs { r.push(x); } } // dest by-ref binding keeps out root", "push-loop-append");
    expect("fn f(xs: i64[:]) { var out: i64[>..] = []; for x in xs { out.push(x); } } // source slice parameter, known root and mask", "push-loop-append");
    expect("fn f() { var out: i64[>..] = []; let base = [1, 2]; let xs = base[..]; for x in xs { out.push(x); } } // source local slice view keeps base root", "push-loop-append");
    expect("fn f(xs: i64[2]&) { var out: i64[>..] = []; for x in xs { out.push(x); } } // source plain reference to fixed array", "push-loop-append");
    expect("fn f(xs: i64[>..]&) { var out: i64[>..] = []; for x in xs { out.push(x); } } // source plain reference to grow array", "push-loop-append");
    expect("root struct S { xs: i64[>..] } fn f(s: S&) { var out: i64[>..] = []; for x in s.xs { out.push(x); } } // source root-struct field on parameter, distinct from local dest", "push-loop-append");
    expect("const xs: i64[2] = [1, 2]; fn f() { var out: i64[>..] = []; for x in xs { out.push(x); } } // source const fixed array loads plain", "push-loop-append");
    expect("fn f() { var out: i64[>..] = []; let xs: i64[..4] = [1, 2]; for x in xs { out.push(x); } } // source limited array", "push-loop-append");
    expect("fn f(r: i64[2]&<u32>) { var out: i64[>..] = []; for x in r { out.push(x); } } // source relative reference loads as plain reference", "push-loop-append");
    expect("struct P { a: i64 } fn f() { var out: P[>..] = []; let xs = [P { a: 1 }, P { a: 2 }]; for x in xs { out.push(x); } } // fixed-class struct element, no linear or self-relative values", "push-loop-append");
    expect("fn f() { var out: i64[:][>..] = []; let base = [1, 2]; let xs = [base[..], base[..]]; for x in xs { out.push(x); } } // fixed-class slice element has known size and properties", "push-loop-append");
    expect("fn f(m: i64[2][2]&) { var out: i64[>..] = []; for x in m[0] { out.push(x); } } // source constant array index keeps array root", "push-loop-append");
    expect("struct R { r: i64[>..]& } fn f() { var out: R[>..] = []; var g: i64[>..] = []; let xs = [R { r: g }]; for x in xs { out.push(x); } } // plain reference field is neither linear nor self-relative", "push-loop-append");
    expect("fn f() { var out: i64[>..] = []; for x in [1, 2] { out.push(x); } } // source array literal has a fresh temp root", "push-loop-append");
    expect("fn f() { var xs: i64[>..] = [1, 2]; fn inner() { var out: i64[>..] = []; for x in xs { out.push(x); } } } // captured local source vs nested local dest are distinct roots", "push-loop-append");
    // Unknown facts stay silent: each comment names the fact that blocks.
    expect("fn f() { var out: i64[>..] = []; var r: i64[>..]& = out; for x in r { out.push(x); } } // reference binding alias keeps out root", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; let arr: (i64[>..]&)[1] = [&out]; for x in xs { arr[0].push(x); } } // dest root unknown through a reference element", "");
    expect("fn f(m: i64[2][2]&, i: i64) { var out: i64[>..] = []; for x in m[i] { out.push(x); } } // source root unknown for a dynamic array index", "");
    expect("fn f() { var out: i64[>..] = []; let base = [1, 2]; var xs: i64[:] = base[..]; let r: i64[:]& = xs; for x in r { out.push(x); } } // source root unknown through a reference to a slice", "");
    expect("fn set(s: i64[:]&, other: i64[>..]&) { s = other[..]; } fn f() { var out: i64[>..] = []; var y: i64[>..] = [1]; var s: i64[:] = y[..]; let refs: (i64[:]&)[1] = [s]; set(refs[0], out); for x in s { out.push(x); } } // slice root unknown after its slot escapes through an aggregate reference", "");
    expect("root struct S { let out: i64[>..] = [] } fn f(s: S&) { let xs = [1, 2]; for x in xs { s.out.push(x); } } // destination field is read-only: writability NO", "");
    expect("fn f() { var out: i64[] = [1, 2]; let xs = [1, 2]; for x in xs { out.push(x); } } // destination kind variable is not covered", "");
    expect("enum E<T> { A { r: T& } } fn f(xs: E<i64>[>..]) { var out: E<i64>[>..] = []; for x in xs { out.push(x); } } // element size unknown for uninstantiated generic payload layout", "");
    expect("struct G<T> { x: T } fn f<T>(out: G<T>[>..], xs: G<T>[>..]) { for x in xs { out.push(x); } } // generic element type, fixed class, linear and self-relative facts unknown", "");
    expect("fn make() -> i64[>..] { var a: i64[>..] = [1, 2]; return a; } fn f() { var out: i64[>..] = []; let xs = make(); for x in xs { out.push(x); } } // source from a call: iterable kind and element are unknown", "");
    expect("fn f() { var out: i64[>..] = []; var other: i64[>..] = [1, 2]; out = copy(other); let xs = [1, 2]; for x in xs { out.push(x); } } // destination reassigned: root unknown after mutation", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [9223372036854775808]; for x in xs { out.push(x); } } // large unsigned literal source versus i64 destination: element types differ", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [9223372036854775808, 1]; for x in xs { out.push(x); } } // i64 destination: compiler rejects source u64 element", "");
    expect("fn f() { var out: u64[>..] = []; let xs = [1, 2]; for x in xs { out.push(x); } } // u64 destination with i64 source: compiler rejects sign change", "");
    expect("enum E { A { x: (linear i64) } } fn f() { var out: E[>..] = []; var xs: E[>..] = []; for x in xs { out.push(x); } } // enum payload holds a linear value", "");
    expect("fn f() { var out: i64[>..] = []; let xs = [1, 2]; for x, i in xs { out.push(x); } } // index binder is not a plain loop variable", "");
    expect("fn f<T>(xs: T) { const out: i64[>..] = []; let ys = [1, 2]; for x in ys { out.push(x); } } // destination const local grow array: writability NO (uninstantiated generic keeps the compiler-valid program form)", "");
    expect("fn f() { var out: i64[>..] = []; let xs: i64[] = [1, 2, 3]; for x in xs { out.push(x); } } // source variable array kind is not covered", "");
    expect("fn f() { var a1: i64[>..] = []; var a2: i64[>..] = [1, 2]; var rr: i64[>..]& = a1; let alias = rr; print(alias); rr .= a2; for x in a2 { rr.push(x); } } // reassigned reference root: mutation marking must not cache a root before all writes", "");
    expect("fn f() { var a2: i64[>..] = [1, 2]; var g: i64[>..] = []; let alias = g; print(alias); g = copy(a2); for x in a2 { g.push(x); } } // reassigned grow array root: mutation marking must not cache a root before all writes", "");
    expect("struct Box<T> { x: i64 } fn f<T>(xs: Box<i64>[>..]) { var out: Box<T>[>..] = []; for x in xs { out.push(x); } } // generic argument versus concrete element: equality unknown", "");
}
