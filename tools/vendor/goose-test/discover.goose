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
    if a.len > 2 && a[1] == "--index" {
        for path in a[2..] {
            var contents: u8[>..] = [];
            if !read_file(path, contents) { abort(path); }
            var start = 0;
            for c, i in path { if c == '/' { start = i + 1; } }
            var depth = 0; var cursor = 0;
            while cursor < contents.len {
                let word = token(contents, cursor);
                if word == "{" { depth++; }
                else if word == "}" { depth--; }
                else if depth == 0 && word == "fn" {
                    let f = token(contents, cursor);
                    if starts_with(f, "test_") { print(path, " ", path[start..path.len - 6], "::", f); }
                }
            }
        }
        return;
    }
    if a.len != 6 { abort("expected source, module, relative package directory, backend, output"); }
    if a[2] == "std" || a[2] == "os" || a[2] == "json" || a[2] == "goose_test_runner" {
        abort(str("suite module name conflicts with framework package: ", a[2]));
    }
    var text: u8[>..] = [];
    if !read_file(a[1], text) { abort(a[1]); }
    let src = text[..];
    var packages: (const u8[:])[>..] = [];
    var paths:    (const u8[:])[>..] = [];
    var local_testing = false; var short_process = false;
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
                if pkg == "testing" { local_testing = true; }
                packages.push(pkg);
                paths.push(target);
                if pkg == a[2] || file_exists(str(parent(a[1]), "/", target, "/", a[2], ".goose")) { need_wrap = true; }
            } else if pkg == "process" { short_process = true; }
        } else if word == "fn" {
            let f_pos = i;
            let f = token(src, i);
            if !starts_with(f, "test_") {
                // Preflight: a non-generic helper taking Test& cannot call a
                // boundary assertion; report the fix before the compiler's
                // internal "return from execute" error obscures it.
                var is_generic = false;
                var receiver: const u8[:] = src[..0];
                var in_params = 0;
                var previous: const u8[:] = src[..0];
                while i < src.len {
                    let tok = token(src, i);
                    if tok == "" || tok == "{" || tok == ";" { break; }
                    if tok == "(" { in_params++; }
                    else if tok == ")" && in_params > 0 { in_params--; }
                    else if tok == "<" && in_params == 0 { is_generic = true; }
                    else if tok == ":" && in_params == 1 {
                        var next = i;
                        if token(src, next) == "Test" && token(src, next) == "&" { receiver = previous; }
                    }
                    previous = tok;
                }
                var body_depth = if i > 0 && src[i - 1] == '{' { 1 } else { 0 };
                var boundary: u8[>..] = [];
                while i < src.len && body_depth > 0 {
                    let tok = token(src, i);
                    if tok == "{" { body_depth++; }
                    else if tok == "}" { body_depth--; }
                    else if tok == "." && receiver.len > 0 && previous == receiver && !is_generic {
                        var next = i;
                        let member = token(src, next);
                        if token(src, next) == "(" && find(" fail fail_raw truth equal not_equal skip contains excludes empty nonempty starts_with ends_with approx json_equal bytes_equal file_equal same_file snapshot pending xfail row_return done_row context contains_item excludes_item same_items same_set less greater in_range expect_entries expect_assertions expect_cases record is_some is_none require_some is_false sorted unique same_multiset file_exists dir_exists exists absent sandbox temp_dir fixture make_fixture_dir fixture_path read_fixture copy_fixture write_fixture binary named named_id each cases generated ", str(" ", member, " ")) >= 0 {
                            boundary.clear(); boundary.append(member);
                        }
                    }
                    previous = tok;
                }
                if boundary.len > 0 {
                    var line_no = 1;
                    for c in src[..f_pos] { if c == '\n' { line_no++; } }
                    abort(str("helper ", f, " at ", a[1], ":", line_no, " takes Test& and calls ", receiver, ".", boundary, "; make it generic in ", receiver, ": fn ", f, "<T>(", receiver, ": T&, ...)"));
                }
                continue;
            }
            for previous in found { if previous == f { abort(str("duplicate test: ", f)); } }
            found.push(f);
            for c in src[offset..i] { if c == '\n' { line++; } } offset = i;
            format(names, "if id==", n, " {return \"", a[2], "::", f, " (", a[1], ":", line, ")\";}\n");
            var peek = i;
            let plain = token(src, peek) == "(" && token(src, peek) == ")";
            format(calls, "if id==", n, " {", f, if plain { "();" } else { "(t);" }, "return;}\n"); n++;
        }
    }
    if n == 0 { abort("no test_ functions"); }
    let base: u8[>..] = if need_wrap { str("./wrap/", parent(a[1])) } else { a[3] };
    var imports = str("import std;\nimport os;\n");
    if need_wrap { format(imports, "import goose_test_suite from \"", base, "\";\n"); }
    else { format(imports, "import ", a[2], " from \"", base, "\";\n"); }
    for j in packages.len { format(imports, "import ", packages[j], " from \"", base, "/", paths[j], "\";\n"); }
    if !local_testing { imports.append("import testing from \"./framework/testing\";\n"); }
    if short_process { imports.append("import process from \"./framework/process\";\n"); }
    var output = str(imports, "import json;\nnamespace goose_test_runner;\nlet total_tests=", n, ";\n", names, "abort(\"invalid test ID\"); return \"\";}\n", calls, "abort(\"invalid test ID\");}\n", embed_file("runner/reports.inc"), embed_file("runner/common.inc"));
    if a[4] == "parallel" { output.append(embed_file("runner/parallel.inc")); }
    else { output.append(embed_file("runner/serial.inc")); }
    if !write_file(a[5], output) { abort(a[5]); }
}
