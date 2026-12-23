import std;
import os;
// Consume a lexical token. Never inspect comment or literal contents for declarations.
fn token(src: u8[:], pos: i64&) -> const u8[:] {
    while pos < src.len {
        let start = pos;
        let c = src[pos]; pos++;
        if c <= 32 { continue; }
        if starts_with(src[start..], "//") { while pos < src.len && src[pos] != '\n' { pos++; } continue; }
        if starts_with(src[start..], "/*") {
            var depth = 1; pos++;
            while pos < src.len && depth > 0 {
                if starts_with(src[pos..], "/*") { depth++; pos += 2; }
                else if starts_with(src[pos..], "*/") { depth--; pos += 2; }
                else { pos++; }
            }
            if depth != 0 { abort("unterminated comment"); } continue;
        }
        if c == '"' || c == '\'' {
            let raw = start > 0 && src[start - 1] == 'r';
            while pos < src.len {
                let a = src[pos]; pos++;
                if a == c { break; }
                if !raw && a == '\\' && pos < src.len { pos++; }
            }
        } else if ident(c) { while pos < src.len && ident(src[pos]) { pos++; } }
        return src[start..pos];
    }
    return "";
}
fn ident(c: u8) -> bool { (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' }
fn parent(path: u8[:]) -> const u8[:] {
    var i = path.len;
    while i > 0 {
        i--;
        if path[i] == '/' { return path[..i]; }
    }
    return ".";
}
fn main() {
    let a = args();
    if a.len != 6 { abort("expected source, module, relative package directory, backend, output"); }
    if a[2] == "std" || a[2] == "os" || a[2] == "json" || a[2] == "goose_test_runner" {
        abort(str("suite module name conflicts with framework package: ", a[2]));
    }
    var text: u8[>..] = [];
    if !read_file(a[1], text) { abort(a[1]); }
    let src = text[..];
    var packages: (const u8[:])[>..] = [];
    var paths:    (const u8[:])[>..] = [];
    var need_wrap = false;
    var found: (const u8[:])[>..] = [];
    var names = str("fn name(id:i64)->const u8[:] {\n");
    var calls = str("fn invoke(id:i64,t:Test&) {\n");
    var i = 0; var depth = 0; var n = 0; var line = 1; var offset = 0;
    while i < src.len {
        let word = token(src, i);
        if word == "{" { depth++; continue; }
        if word == "}" { depth--; continue; }
        if depth != 0 { continue; }
        if word == "import" {
            let pkg = token(src, i);
            if token(src, i) == "from" {
                if pkg == "std" || pkg == "os" || pkg == "json" || pkg == "goose_test_runner" {
                    abort(str("import package name conflicts with framework package: ", pkg));
                }
                let path = token(src, i);
                if path.len < 3 || path[0] != '"' || path[1] != '.' { abort("only relative local package imports supported"); }
                let target = path[1..path.len - 1];
                packages.push(pkg);
                paths.push(target);
                if pkg == a[2] || file_exists(str(parent(a[1]), "/", target, "/", a[2], ".goose")) { need_wrap = true; }
            }
        } else if word == "fn" {
            let f_pos = i;
            let f = token(src, i);
            if !starts_with(f, "test_") {
                // Preflight: a non-generic helper taking Test& cannot call a
                // boundary assertion; report the fix before the compiler's
                // internal "return from execute" error obscures it.
                var is_generic = false;
                var takes_test_ref = false;
                var in_params = 0;
                var saw_test = false;
                while i < src.len {
                    let tok = token(src, i);
                    if tok == "" || tok == "{" || tok == ";" { break; }
                    if tok == "(" { in_params++; saw_test = false; }
                    else if tok == ")" { if in_params > 0 { in_params--; } saw_test = false; }
                    else if tok == "<" && in_params == 0 { is_generic = true; }
                    else if tok == "Test" && in_params > 0 { saw_test = true; }
                    else if tok == "&" && saw_test { takes_test_ref = true; saw_test = false; }
                    else { saw_test = false; }
                }
                var body_depth = if i > 0 && src[i - 1] == '{' { 1 } else { 0 };
                var boundary: u8[>..] = [];
                while i < src.len && body_depth > 0 {
                    let tok = token(src, i);
                    if tok == "{" { body_depth++; }
                    else if tok == "}" { body_depth--; }
                    else if tok == "." && takes_test_ref && !is_generic {
                        let member = token(src, i);
                        if member == "fail" || member == "fail_raw" || member == "truth" || member == "equal" || member == "not_equal" || member == "skip" || member == "contains" || member == "excludes" || member == "empty" || member == "nonempty" || member == "starts_with" || member == "ends_with" || member == "approx" || member == "json_equal" || member == "bytes_equal" || member == "file_equal" || member == "same_file" || member == "snapshot" || member == "pending" || member == "xfail" || member == "row_return" || member == "done_row" || member == "context" || member == "contains_item" || member == "excludes_item" || member == "same_items" || member == "same_set" || member == "less" || member == "greater" || member == "in_range" || member == "expect_entries" || member == "expect_assertions" || member == "expect_cases" || member == "record" {
                            boundary.clear(); boundary.append(member);
                        }
                    }
                }
                if boundary.len > 0 {
                    var line_no = 1;
                    for c in src[..f_pos] { if c == '\n' { line_no++; } }
                    abort(str("helper ", f, " at ", a[1], ":", line_no, " takes Test& and calls t.", boundary, "; make it generic in t: fn ", f, "<T>(t: T&, ...)"));
                }
                continue;
            }
            for previous in found { if previous == f { abort(str("duplicate test: ", f)); } }
            found.push(f);
            for c in src[offset..i] { if c == '\n' { line++; } } offset = i;
            format(names, "if id==", n, " {return \"", a[2], "::", f, " (", a[1], ":", line, ")\";}\n");
            format(calls, "if id==", n, " {", f, "(t);return;}\n"); n++;
        }
    }
    if n == 0 { abort("no test_ functions"); }
    let base: u8[>..] = if need_wrap { str("./wrap/", parent(a[1])) } else { a[3] };
    var imports = str("import std;\nimport os;\n");
    if need_wrap { format(imports, "import goose_test_suite from \"", base, "\";\n"); }
    else { format(imports, "import ", a[2], " from \"", base, "\";\n"); }
    for j in packages.len { format(imports, "import ", packages[j], " from \"", base, "/", paths[j], "\";\n"); }
    var output = str(imports, "import json;\nnamespace goose_test_runner;\nlet total_tests=", n, ";\n", names, "abort(\"invalid test ID\"); return \"\";}\n", calls, "abort(\"invalid test ID\");}\n", embed_file("runner/reports.inc"), embed_file("runner/common.inc"));
    if a[4] == "parallel" { output.append(embed_file("runner/parallel.inc")); }
    else { output.append(embed_file("runner/serial.inc")); }
    if !write_file(a[5], output) { abort(a[5]); }
}
