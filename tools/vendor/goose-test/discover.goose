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
fn main() {
    let a = args();
    if a.len != 6 { abort("expected source, module, relative package directory, backend, output"); }
    if a[2] == "std" || a[2] == "os" || a[2] == "json" || a[2] == "goose_test_runner" {
        abort(str("suite module name conflicts with framework package: ", a[2]));
    }
    var text: u8[>..] = [];
    if !read_file(a[1], text) { abort(a[1]); }
    let src = text[..];
    var imports = str("import std;\nimport os;\nimport ", a[2], " from \"", a[3], "\";\n");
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
                if pkg == a[2] || pkg == "std" || pkg == "os" || pkg == "json" || pkg == "goose_test_runner" {
                    abort(str("import package name conflicts with framework package: ", pkg));
                }
                let path = token(src, i);
                if path.len < 3 || path[0] != '"' || path[1] != '.' { abort("only relative local package imports supported"); }
                format(imports, "import ", pkg, " from \"", a[3], "/", path[1..], ";\n");
            }
        } else if word == "fn" {
            let f = token(src, i);
            if !starts_with(f, "test_") { continue; }
            for previous in found { if previous == f { abort(str("duplicate test: ", f)); } }
            found.push(f);
            for c in src[offset..i] { if c == '\n' { line++; } } offset = i;
            format(names, "if id==", n, " {return \"", a[2], "::", f, " (", a[1], ":", line, ")\";}\n");
            format(calls, "if id==", n, " {", f, "(t);return;}\n"); n++;
        }
    }
    if n == 0 { abort("no test_ functions"); }
    var output = str(imports, "import json;\nnamespace goose_test_runner;\nlet total_tests=", n, ";\n", names, "abort(\"invalid test ID\"); return \"\";}\n", calls, "abort(\"invalid test ID\");}\n", embed_file("runner/reports.inc"), embed_file("runner/common.inc"));
    if a[4] == "parallel" { output.append(embed_file("runner/parallel.inc")); }
    else { output.append(embed_file("runner/serial.inc")); }
    if !write_file(a[5], output) { abort(a[5]); }
}
