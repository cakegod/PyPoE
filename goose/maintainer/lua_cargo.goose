namespace maintainer;
import .lua_scope;
import std;
import dictionary;
import profiling from "../profiling";

// Static observations only. An unresolved expression is a note, never a
// fabricated node. Every fact occurrence carries exactly its own provenance.
struct CodeSource { title: const u8[:], revision: i64 }
fn code_safe(s: u8[:]) -> bool {
    return s.len > 0 && !contains(s, '\t') && !contains(s, '\r') && !contains(s, '\n') && !contains(s, 0);
}
fn code_evidence(f: profiling::Facts&, evidence: u8[>..]&, source: CodeSource, at: i64, line: i64, certainty: u8[:]) {
    evidence.append(f.rows[at..f.rows.len - 1]);
    format(evidence, "\t", source.title, "\t", source.revision, "\t", line, "\t", certainty, "\n");
}
fn code_link(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, relation: u8[:], kind: u8[:], key: u8[:], certainty: u8[:] = "direct") {
    if !code_safe(key) { return; }
    let at = f.rows.len;
    f.fact_link("Page", s.title, relation, kind, key);
    code_evidence(f, e, s, at, line, certainty);
}
fn code_owned(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, kind: u8[:], id: u8[:], relation: u8[:], target: u8[:], key: u8[:], certainty: u8[:]) {
    if !code_safe(id) || !code_safe(key) { return; }
    let at = f.rows.len;
    f.fact_link(kind, id, relation, target, key);
    code_evidence(f, e, s, at, line, certainty);
}
fn code_unknown(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, label: u8[:], expression: u8[:]) {
    let value = trim(expression);
    if value.len == 0 { return; }
    var end = min(value.len, 512);
    while end > 0 && end < value.len && (value[end] & 0xc0) == 0x80 { end--; }
    if end == 0 { return; }
    let at = f.rows.len;
    f.note("Page", s.title, str(label, "_unresolved"), value[..end]);
    code_evidence(f, e, s, at, line, "unresolved");
}
fn cword(ch: u8) -> bool { return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z') || ch == '_'; }
fn cdigit(ch: u8) -> bool { return ch >= '0' && ch <= '9'; }
fn cident(ch: u8) -> bool { return cword(ch) || cdigit(ch); }
fn cspace(ch: u8) -> bool { return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n' || ch == '\x0c'; }
fn cidentifier(s: u8[:]) -> bool {
    return s.len > 0 && s.len <= 255 && cword(s[0]) && all(s) { cident(it) };
}
fn code_fold(s: u8[:]) -> u8[>..] { var out = str(s); to_lower(out); return out; }
fn normalize_module(s: u8[:]) -> u8[>..] {
    if !code_safe(s) || !wiki_static_title(s) { return []; }
    var name = wiki_title(s);
    if !starts_with(name, "Module:") || name.len == 7 { name.clear(); }
    return name;
}
fn normalize_json_data(s: u8[:]) -> u8[>..] {
    if !code_safe(s) || !wiki_static_title(s) || find(s, "://") >= 0 || starts_with(s, "/") { return []; }
    return wiki_title(s);
}

// One compact token stream per code page. Comments and strings cannot
// impersonate calls. The mate index permits skipping balanced nested values.
enum CodeTokenKind { Word, String, Symbol, Opaque }
struct CodeToken { at: i32, end: i32, line: i32, mate: i32 = -1, kind: CodeTokenKind = CodeTokenKind.Symbol }
fn code_raw(text: u8[:], t: CodeToken) -> const u8[:] { return text[t.at..t.end]; }
fn token_is(text: u8[:], ts: CodeToken[:], i: i64, value: u8[:]) -> bool {
    return i >= 0 && i < ts.len && ts[i].kind != CodeTokenKind.String && ts[i].kind != CodeTokenKind.Opaque && code_raw(text, ts[i]) == value;
}
fn long_open(text: u8[:], at: i64) -> i64 {
    if at >= text.len || text[at] != '[' { return -1; }
    var i = at + 1;
    while i < text.len && text[i] == '=' { i++; }
    return if i < text.len && text[i] == '[' { i - at - 1 } else { -1 };
}
fn long_close(text: u8[:], at: i64, level: i64) -> i64 {
    var p = at + level + 2;
    while p < text.len {
        if text[p] == ']' {
            var j = p + 1;
            while j < text.len && text[j] == '=' { j++; }
            if j < text.len && text[j] == ']' && j - p - 1 == level { return j + 1; }
        }
        p++;
    }
    return text.len;
}
fn code_tokens(text: u8[:], lua: bool, out: CodeToken[>..]&) {
    var p = 0; var line: i32 = 1;
    var stack: i32[>..<] = [];
    while p < text.len {
        let start = p;
        let here = line;
        let ch = text[p]; p++;
        var kind = CodeTokenKind.Symbol;
        var skip = false;
        if cspace(ch) { skip = true; }
        else if lua && starts_with(text[start..], "--") {
            let level = long_open(text, start + 2);
            if level >= 0 { p = long_close(text, start + 2, level); }
            else { while p < text.len && text[p] != '\n' { p++; } }
            skip = true;
        } else if !lua && starts_with(text[start..], "//") {
            while p < text.len && text[p] != '\n' { p++; }
            skip = true;
        } else if !lua && starts_with(text[start..], "/*") {
            let end = find(text[start + 2..], "*/");
            p = if end < 0 { text.len } else { start + end + 4 };
            skip = true;
        } else if ch == '\'' || ch == '"' || (!lua && ch == '`') {
            kind = if ch == '`' { CodeTokenKind.Opaque } else { CodeTokenKind.String };
            var closed = false;
            while p < text.len {
                let next = text[p]; p++;
                if next == '\\' && p < text.len { p++; }
                else if next == ch { closed = true; break; }
            }
            if !closed { kind = CodeTokenKind.Opaque; }
        } else if lua && ch == '[' && long_open(text, start) >= 0 {
            p = long_close(text, start, long_open(text, start)); kind = CodeTokenKind.String;
        } else if !lua && ch == '$' { kind = CodeTokenKind.Word; }
        else if cword(ch) {
            while p < text.len && cident(text[p]) { p++; }
            kind = CodeTokenKind.Word;
        } else if !lua && ch == '/' {
            // Conservatively treat a same-line slash literal as opaque. This
            // can miss division followed by a call, but cannot mine regex text.
            var end = p; var cls = false;
            while end < text.len && text[end] != '\n' && text[end] != '\r' {
                if text[end] == '\\' && end + 1 < text.len { end += 2; continue; }
                if text[end] == '[' { cls = true; }
                else if text[end] == ']' { cls = false; }
                else if text[end] == '/' && !cls { p = end + 1; kind = CodeTokenKind.Opaque; break; }
                end++;
            }
        }
        for c in text[start..p] { if c == '\n' { line++; } }
        if skip { continue; }
        let id = out.len as i32;
        out.push(CodeToken { start as i32, p as i32, here, -1, kind });
        if kind != CodeTokenKind.Symbol { continue; }
        if ch == '(' || ch == '{' || ch == '[' { stack.push(id); }
        else if ch == ')' || ch == '}' || ch == ']' {
            if stack.len == 0 { continue; }
            let top = stack[stack.len - 1];
            let open = text[out[top].at];
            if (open == '(' && ch == ')') || (open == '[' && ch == ']') || (open == '{' && ch == '}') {
                out[top].mate = id; out[id].mate = top; stack.pop_n(1);
            } else { stack.clear(); }
        }
    }
}
fn code_literal(text: u8[:], t: CodeToken) -> const u8[:] {
    if t.kind != CodeTokenKind.String { return ""; }
    let raw = code_raw(text, t);
    if raw.len < 2 { return ""; }
    if raw[0] == '[' {
        let level = long_open(raw, 0);
        if level < 0 || raw.len < 2 * (level + 2) || raw[raw.len - 1] != ']' { return ""; }
        let suffix = raw[raw.len - level - 2..];
        if suffix[0] != ']' { return ""; }
        for c in suffix[1..suffix.len - 1] { if c != '=' { return ""; } }
        let body = raw[level + 2..raw.len - level - 2];
        if starts_with(body, "\r\n") { return body[2..]; }
        if starts_with(body, "\n") { return body[1..]; }
        return body;
    }
    // A nontrivial Lua/JS escape is an unresolved literal, not a guessed title.
    let body = raw[1..raw.len - 1];
    if contains(body, '\\') || raw[raw.len - 1] != raw[0] { return ""; }
    return body;
}
struct CodeRange { first: i64, end: i64 }
fn code_expression(text: u8[:], ts: CodeToken[:], r: CodeRange) -> const u8[:] {
    return if r.first >= 0 && r.first < r.end && r.end <= ts.len { text[ts[r.first].at..ts[r.end - 1].end] } else { "" };
}
fn code_args(text: u8[:], ts: CodeToken[:], first: i64, end: i64) -> CodeRange[>..] {
    var ranges: CodeRange[>..] = [];
    var at = first; var begin = first;
    while at < end {
        let t = ts[at];
        if token_is(text, ts, at, ",") || token_is(text, ts, at, ";") {
            if at > begin { ranges.push(CodeRange { begin, at }); }
            begin = at + 1;
        } else if t.mate > at { at = t.mate; }
        at++;
    }
    if end > begin { ranges.push(CodeRange { begin, end }); }
    return ranges;
}
fn literal_expr(text: u8[:], ts: CodeToken[:], r: CodeRange) -> const u8[:] {
    return if r.end == r.first + 1 { code_literal(text, ts[r.first]) } else { "" };
}
fn dotted_path(text: u8[:], ts: CodeToken[:], r: CodeRange) -> u8[>..] {
    var result: u8[>..] = [];
    if r.end <= r.first { return result; }
    for i in r.first..r.end {
        if (i - r.first) % 2 == 0 {
            if ts[i].kind != CodeTokenKind.Word { result.clear(); return result; }
        } else if !token_is(text, ts, i, ".") { result.clear(); return result; }
        result.append(code_raw(text, ts[i]));
    }
    if (r.end - r.first) % 2 == 0 { result.clear(); }
    return result;
}
fn object_key_end(text: u8[:], ts: CodeToken[:], r: CodeRange) -> i64 {
    if r.end <= r.first + 2 { return -1; }
    if ts[r.first].kind == CodeTokenKind.Word && token_is(text, ts, r.first + 1, "=") { return r.first + 1; }
    if token_is(text, ts, r.first, "[") && ts[r.first].mate == r.first + 2 && token_is(text, ts, r.first + 3, "=") && r.end > r.first + 4
        && code_literal(text, ts[r.first + 1]).len > 0 { return r.first + 3; }
    return -1;
}
fn object_key(text: u8[:], ts: CodeToken[:], r: CodeRange, eq: i64) -> const u8[:] {
    return if eq == r.first + 1 { code_raw(text, ts[r.first]) } else if eq == r.first + 3 { code_literal(text, ts[r.first + 1]) } else { text[..0] };
}
fn code_value(text: u8[:], ts: CodeToken[:], r: CodeRange, name: u8[:]) -> CodeRange {
    if r.end < r.first + 2 || !token_is(text, ts, r.first, "{") || ts[r.first].mate != r.end - 1 { return CodeRange { -1, -1 }; }
    var result = CodeRange { -1, -1 };
    for arg in code_args(text, ts, r.first + 1, r.end - 1) {
        let eq = object_key_end(text, ts, arg);
        if eq >= 0 && object_key(text, ts, arg, eq) == name {
            if result.first >= 0 { return CodeRange { -1, -1 }; }
            result = CodeRange { eq + 1, arg.end };
        } else if eq < 0 && token_is(text, ts, arg.first, "[") {
            // A computed table key may overwrite the requested member.
            return CodeRange { -1, -1 };
        }
    }
    return result;
}

struct QueryTable { table: const u8[:], alias: const u8[:], certainty: const u8[:] }
fn owned_table(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, table: u8[:], certainty: u8[:]) {
    if cidentifier(table) { code_owned(f, e, s, line, "CargoTable", table, "declared_by", "Page", s.title, certainty); }
}
fn owned_field(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, table: u8[:], field: u8[:], certainty: u8[:]) {
    if !cidentifier(table) || !cidentifier(field) { return; }
    let id = str(table, ".", field);
    code_owned(f, e, s, line, "CargoField", id, "in_table", "CargoTable", table, certainty);
    code_owned(f, e, s, line, "CargoField", id, "declared_by", "Page", s.title, certainty);
}
fn table_list(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, list: u8[:], line: i64, certainty: u8[:], tables: QueryTable[>..]&) {
    if !sql_static(list) {
        code_unknown(f, e, s, line, "cargo_tables", list);
        tables.push(QueryTable { "", "", "unresolved" });
        return;
    }
    for element in split(list, ',') {
        let name, alias, found = split_once(trim(element), '=');
        let table = trim(name);
        let as_name = if found { trim(alias) } else { table };
        if !cidentifier(table) || !cidentifier(as_name) {
            code_unknown(f, e, s, line, "cargo_tables", element);
            tables.push(QueryTable { "", "", "unresolved" });
            continue;
        }
        code_link(f, e, s, line, "queries", "CargoTable", table, certainty);
        tables.push(QueryTable { table, as_name, certainty });
    }
}
fn field_use(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, tables: QueryTable[:], qualifier: u8[:], field: u8[:], line: i64, certainty: u8[:]) -> bool {
    if !cidentifier(field) { return false; }
    var found_at = -1; var incomplete = false;
    for table, i in tables {
        if table.table.len == 0 {
            incomplete = true;
            if qualifier.len == 0 { return false; }
            continue;
        }
        if qualifier.len == 0 || table.alias == qualifier {
            if found_at >= 0 && tables[found_at].table != table.table { return false; }
            found_at = i;
        }
    }
    if found_at < 0 { return false; }
    let table = tables[found_at];
    let status = if incomplete || table.certainty != "direct" || certainty != "direct" { "candidate" } else { "direct" };
    code_link(f, e, s, line, "reads_field", "CargoField", str(table.table, ".", field), status);
    return true;
}
fn sql_quotes(text: u8[:], at: i64) -> i64 {
    let quote = text[at]; var p = at + 1;
    while p < text.len {
        let c = text[p]; p++;
        if c == '\\' && p < text.len { p++; }
        else if c == quote {
            if p < text.len && text[p] == quote { p++; continue; }
            return p;
        }
    }
    return text.len;
}
fn sql_static(text: u8[:]) -> bool {
    return find(text, "{{") < 0 && find(text, "}}") < 0 && find(text, "--") < 0 && find(text, "/*") < 0 && find(text, "#") < 0 && !contains(text, ';');
}
fn qualified_fields(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, tables: QueryTable[:], sql: u8[:], base_line: i64) -> i64 {
    var line = base_line;
    if !sql_static(sql) { return 0; }
    var p = 0; var count = 0;
    while p < sql.len {
        let ch = sql[p];
        if ch == '\'' || ch == '"' || ch == '`' {
            let end = sql_quotes(sql, p);
            for c in sql[p..end] { if c == '\n' { line++; } }
            p = end; continue;
        }
        if ch == '\n' { line++; }
        if !cword(ch) { p++; continue; }
        let start = p; p++;
        while p < sql.len && cident(sql[p]) { p++; }
        if p >= sql.len || sql[p] != '.' || start > 0 && (cident(sql[start - 1]) || sql[start - 1] == '.') { continue; }
        let dot = p; p++;
        if p >= sql.len || !cword(sql[p]) { continue; }
        p++;
        while p < sql.len && cident(sql[p]) { p++; }
        if p < sql.len && sql[p] == '.' { continue; }
        if field_use(f, e, s, tables, sql[start..dot], sql[dot + 1..p], line, "candidate") { count++; }
    }
    return count;
}
fn projection(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, tables: QueryTable[:], raw: u8[:], line: i64, certainty: u8[:]) {
    let value = trim(raw);
    if value.len == 0 { return; }
    if !sql_static(value) { code_unknown(f, e, s, line, "cargo_fields", value); return; }
    let left, alias, has_alias = split_once(value, '=');
    let folded = code_fold(left);
    let as_at = find(folded, " as ");
    let field_expr = trim(if as_at >= 0 { left[..as_at] } else { left });
    let qualifier, field, dotted = split_once(field_expr, '.');
    if dotted && cidentifier(qualifier) && cidentifier(field) {
        if field_use(f, e, s, tables, qualifier, field, line, certainty) { return; }
    } else if cidentifier(field_expr) && code_fold(field_expr) != "null" {
        if field_use(f, e, s, tables, "", field_expr, line, certainty) { return; }
    } else if qualified_fields(f, e, s, tables, field_expr, line) > 0 { return; }
    code_unknown(f, e, s, line, "cargo_fields", value);
}
fn field_list(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, tables: QueryTable[:], raw: u8[:], line: i64, certainty: u8[:]) {
    var p = 0; var start = 0; var depth = 0;
    while p < raw.len {
        let ch = raw[p];
        if ch == '\'' || ch == '"' || ch == '`' { p = sql_quotes(raw, p); continue; }
        if ch == '(' { depth++; } else if ch == ')' { depth--; }
        else if ch == ',' && depth == 0 {
            projection(f, e, s, tables, raw[start..p], line, certainty); start = p + 1;
        }
        p++;
    }
    projection(f, e, s, tables, raw[start..], line, certainty);
}

// Recognize only a unique literal assignment to a static dotted path.
// This is candidate evidence, not execution or a proof of Lua dataflow.
root struct CodeDefs {
    names:  u8[>..]                            = [],
    values: dictionary<const u8[:], CodeRange> = dictionary<const u8[:], CodeRange> {},
}
fn literal_definitions(text: u8[:], ts: CodeToken[:], defs: CodeDefs&, locals: LuaLocals&) {
    var i = 0;
    while i < ts.len {
        if ts[i].kind != CodeTokenKind.Word || token_is(text, ts, i - 1, ".") || token_is(text, ts, i - 1, ":") { i++; continue; }
        var end = i + 1;
        while end + 1 < ts.len && token_is(text, ts, end, ".") && ts[end + 1].kind == CodeTokenKind.Word { end += 2; }
        let assignment = lhs_assignment(text, ts, i, end);
        if assignment >= 0 && assignment + 1 < ts.len {
            let path = dotted_path(text, ts, CodeRange { i, end });
            let value = assignment + 1;
            let good = assignment == end && !token_is(text, ts, i - 1, ",") && locals.valid && locals.owner[i] == 0 && token_is(text, ts, value, "{") && ts[value].mate > value;
            let hit = defs.values.get(path);
            if hit { hit.first = -1; hit.end = -1; }
            else {
                let key = defs.names.len; defs.names.append(path);
                defs.values.insert(defs.names[key..], if good { CodeRange { value, ts[value].mate + 1 } } else { CodeRange { -1, -1 } });
            }
        }
        i = end;
    }
}
fn config_ancestors(defs: CodeDefs&, path: u8[:]) -> bool {
    for ch, i in path {
        if ch != '.' { continue; }
        let parent = defs.values.get(path[..i]);
        if parent && parent.first < 0 { return false; }
    }
    return true;
}
fn resolve_object(text: u8[:], ts: CodeToken[:], defs: CodeDefs&, r: CodeRange) -> CodeRange {
    if r.first < 0 || r.end <= r.first { return CodeRange { -1, -1 }; }
    if token_is(text, ts, r.first, "{") && ts[r.first].mate == r.end - 1 { return r; }
    let path = dotted_path(text, ts, r);
    let hit = defs.values.get(path);
    if hit && hit.first >= 0 && config_ancestors(defs, path) { return hit; }
    return CodeRange { -1, -1 };
}
fn resolved_table(text: u8[:], ts: CodeToken[:], defs: CodeDefs&, locals: LuaLocals&, r: CodeRange) -> const u8[:] {
    let literal = literal_expr(text, ts, r);
    if literal.len > 0 { return literal; }
    if r.first < 0 || r.end <= r.first { return ""; }
    let owner = binding_at(locals, text, ts, r.first);
    if owner >= 0 && locals.bindings[owner].scope != 0 { return ""; }
    let path = dotted_path(text, ts, r);
    if !ends_with(path, ".table") || defs.values.contains(path) || !config_ancestors(defs, path) { return ""; }
    let hit = defs.values.get(path[..path.len - 6]);
    if !hit || hit.first < 0 { return ""; }
    return literal_expr(text, ts, code_value(text, ts, hit, "table"));
}
fn schema_fields(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:], fields: CodeRange, table: u8[:], factory: bool, certainty: u8[:]) {
    if fields.first < 0 || !token_is(text, ts, fields.first, "{") || ts[fields.first].mate != fields.end - 1 { return; }
    for field in code_args(text, ts, fields.first + 1, fields.end - 1) {
        if field.end < field.first + 3 || !token_is(text, ts, field.first + 1, "=") { continue; }
        if factory {
            let name = code_value(text, ts, CodeRange { field.first + 2, field.end }, "field");
            if name.first >= 0 {
                owned_field(f, e, s, ts[name.first].line, table, literal_expr(text, ts, name), certainty);
            }
        } else if ts[field.first].kind == CodeTokenKind.Word {
            let name = code_raw(text, ts[field.first]);
            if name != "_table" { owned_field(f, e, s, ts[field.first].line, table, name, certainty); }
        }
    }
}
fn lua_schema(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:], defs: CodeDefs&, locals: LuaLocals&, args: CodeRange[:], line: i64, factory: bool, certainty: u8[:]) {
    if args.len == 0 { return; }
    if factory {
        let data = code_value(text, ts, args[0], "data");
        let root = if data.first >= 0 { binding_at(locals, text, ts, data.first) } else { -1 };
        let scoped = literal_object(text, ts, locals, data);
        let object = if scoped.first >= 0 { scoped } else if root < 0 || locals.bindings[root].scope == 0 && data.end > data.first + 1 { resolve_object(text, ts, defs, data) } else { CodeRange { -1, -1 } };
        let table_field = code_value(text, ts, object, "table");
        let name = literal_expr(text, ts, table_field);
        if !cidentifier(name) { code_unknown(f, e, s, line, "cargo_declare", code_expression(text, ts, args[0])); return; }
        owned_table(f, e, s, ts[table_field.first].line, name, "candidate");
        schema_fields(f, e, s, text, ts, code_value(text, ts, object, "fields"), name, true, "candidate");
    } else {
        let object = literal_object(text, ts, locals, args[0]);
        let name = if object.first >= 0 { literal_expr(text, ts, code_value(text, ts, object, "_table")) } else { literal_expr(text, ts, args[0]) };
        if !cidentifier(name) { code_unknown(f, e, s, line, "cargo_declare", code_expression(text, ts, args[0])); return; }
        let status = if object.first >= 0 && object.first != args[0].first { "candidate" } else { certainty };
        owned_table(f, e, s, line, name, status);
        if object.first >= 0 { schema_fields(f, e, s, text, ts, object, name, false, status); }
        else if args.len > 1 { schema_fields(f, e, s, text, ts, args[1], name, false, status); }
    }
}
fn lua_query(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:], defs: CodeDefs&, locals: LuaLocals&, args: CodeRange[:], line: i64, certainty: u8[:]) {
    if args.len == 0 { return; }
    var tables:    QueryTable[>..] = [];
    var additions: CodeRange[>..]  = [];
    let resolved = local_source(locals, text, ts, args[0], additions);
    let source = if resolved.first >= 0 { resolved } else { args[0] };
    let source_status = if resolved.first >= 0 { "candidate" } else { certainty };
    if token_is(text, ts, source.first, "{") && ts[source.first].mate == source.end - 1 {
        for arg in code_args(text, ts, source.first + 1, source.end - 1) {
            let table = resolved_table(text, ts, defs, locals, arg);
            let status = if literal_expr(text, ts, arg).len > 0 { source_status } else { "candidate" };
            if table.len > 0 { table_list(f, e, s, table, ts[arg.first].line, status, tables); }
            else {
                code_unknown(f, e, s, ts[arg.first].line, "cargo_tables", code_expression(text, ts, arg));
                tables.push(QueryTable { "", "", "unresolved" });
            }
        }
    } else {
        let table = resolved_table(text, ts, defs, locals, source);
        if table.len > 0 { table_list(f, e, s, table, if resolved.first >= 0 { ts[source.first].line } else { line }, if literal_expr(text, ts, source).len > 0 { source_status } else { "candidate" }, tables); }
        else {
            code_unknown(f, e, s, line, "cargo_tables", code_expression(text, ts, args[0]));
            tables.push(QueryTable { "", "", "unresolved" });
        }
    }
    for addition in additions {
        table_list(f, e, s, literal_expr(text, ts, addition), ts[addition.first].line, "candidate", tables);
    }

    if args.len > 1 {
        additions.clear();
        let resolved_fields = local_source(locals, text, ts, args[1], additions);
        let fields = if resolved_fields.first >= 0 { resolved_fields } else { args[1] };
        let status = if resolved_fields.first >= 0 { "candidate" } else { certainty };
        if token_is(text, ts, fields.first, "{") && ts[fields.first].mate == fields.end - 1 {
            for arg in code_args(text, ts, fields.first + 1, fields.end - 1) {
                let value = literal_expr(text, ts, arg);
                if value.len > 0 { field_list(f, e, s, tables, value, ts[arg.first].line, status); }
                else { code_unknown(f, e, s, ts[arg.first].line, "cargo_fields", code_expression(text, ts, arg)); }
            }
        } else {
            let value = literal_expr(text, ts, fields);
            if value.len > 0 { field_list(f, e, s, tables, value, ts[fields.first].line, status); }
            else { code_unknown(f, e, s, ts[fields.first].line, "cargo_fields", code_expression(text, ts, fields)); }
        }
        for addition in additions {
            field_list(f, e, s, tables, literal_expr(text, ts, addition), ts[addition.first].line, "candidate");
        }
    }
    if args.len > 2 {
        let query = args[2];
        let id = local_id(locals, text, ts, query);
        if id >= 0 && local_value(locals, text, ts, query).first < 0 {
            code_unknown(f, e, s, ts[query.first].line, "cargo_conditions", code_expression(text, ts, query));
        } else if id < 0 && !token_is(text, ts, query.first, "{") {
            code_unknown(f, e, s, ts[query.first].line, "cargo_conditions", code_expression(text, ts, query));
        }
        for key in ["where", "join", "join on", "groupBy", "orderBy", "having"] {
            let resolved_query = local_value(locals, text, ts, query, key);
            let arg = code_value(text, ts, if resolved_query.first >= 0 { resolved_query } else { query }, key);
            if arg.first < 0 { continue; }
            let value = literal_expr(text, ts, arg);
            if value.len > 0 { qualified_fields(f, e, s, tables, value, ts[arg.first].line); }
            else { code_unknown(f, e, s, ts[arg.first].line, "cargo_condition", code_expression(text, ts, arg)); }
        }
    }
}

fn populated_field(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, table: u8[:], name: u8[:], status: u8[:]) {
    code_link(f, e, s, line, "writes_field", "CargoField", str(table, ".", name), status);
    code_owned(f, e, s, line, "CargoField", str(table, ".", name), "populated_by", "Page", s.title, "candidate");
}
fn literal_object(text: u8[:], ts: CodeToken[:], locals: LuaLocals&, r: CodeRange) -> CodeRange {
    if token_is(text, ts, r.first, "{") && ts[r.first].mate == r.end - 1 { return r; }
    return local_value(locals, text, ts, r, "", true);
}
fn lua_store(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:], defs: CodeDefs&, locals: LuaLocals&, args: CodeRange[:], line: i64, certainty: u8[:]) {
    if args.len == 0 { return; }
    var object = literal_object(text, ts, locals, args[0]);
    var table = literal_expr(text, ts, args[0]);
    var status: const u8[:] = certainty;
    if object.first >= 0 {
        table = resolved_table(text, ts, defs, locals, code_value(text, ts, object, "_table"));
        if object.first != args[0].first || literal_expr(text, ts, code_value(text, ts, object, "_table")).len == 0 { status = "candidate"; }
    } else if args.len > 1 {
        object = literal_object(text, ts, locals, args[1]);
        if object.first != args[1].first { status = "candidate"; }
    }
    if !cidentifier(table) { code_unknown(f, e, s, line, "cargo_store", code_expression(text, ts, args[0])); return; }
    code_link(f, e, s, line, "stores", "CargoTable", table, status);
    if object.first < 0 { return; }
    let fields = code_args(text, ts, object.first + 1, object.end - 1);
    var counts = dictionary<const u8[:], i64> {};
    for field in fields {
        let eq = object_key_end(text, ts, field);
        if eq < 0 {
            code_unknown(f, e, s, ts[field.first].line, "cargo_store_fields", code_expression(text, ts, field));
            return; // a computed/list key could overwrite a named payload field
        }
        counts.update(object_key(text, ts, field, eq), 0) { count => count++; };
    }
    for field in fields {
        let eq = object_key_end(text, ts, field);
        let key = object_key(text, ts, field, eq);
        if key == "_table" || !cidentifier(key) { continue; }
        let count = counts.get(key);
        if !count || count != 1 {
            code_unknown(f, e, s, ts[field.first].line, "cargo_store_fields", code_expression(text, ts, field));
            continue;
        }
        if field.end == eq + 2 && token_is(text, ts, eq + 1, "nil") { continue; }
        // Literal constructor keys at an observed store call are writer
        // evidence, not proof of a populated Cargo row.
        populated_field(f, e, s, ts[field.first].line, table, key, "candidate");
    }
}

fn code_call(text: u8[:], ts: CodeToken[:], i: i64, lua: bool) -> CodeRange[>..] {
    var args: CodeRange[>..] = [];
    if i >= ts.len { return args; }
    if token_is(text, ts, i, "(") && ts[i].mate > i {
        return code_args(text, ts, i + 1, ts[i].mate);
    }
    if lua && (token_is(text, ts, i, "{") && ts[i].mate > i || ts[i].kind == CodeTokenKind.String) {
        args.push(CodeRange { i, if ts[i].kind == CodeTokenKind.String { i + 1 } else { ts[i].mate + 1 } });
    }
    return args;
}
fn cargo_require(text: u8[:], ts: CodeToken[:], i: i64) -> i64 {
    if !token_is(text, ts, i, "require") { return -1; }
    let args = code_call(text, ts, i + 1, true);
    if args.len != 1 { return -1; }
    let name = normalize_module(literal_expr(text, ts, args[0]));
    if name != "Module:Cargo" && name != "Module:Cargo/sandbox" { return -1; }
    return if token_is(text, ts, i + 1, "(") { ts[i + 1].mate + 1 } else { i + 2 };
}

fn mw_cargo(text: u8[:], ts: CodeToken[:], i: i64) -> bool {
    return token_is(text, ts, i, "mw") && token_is(text, ts, i + 1, ".") && token_is(text, ts, i + 2, "ext") && token_is(text, ts, i + 3, ".") && token_is(text, ts, i + 4, "cargo");
}
// Reject a static binding whenever the same identifier can be rebound,
// even in another lexical scope. This intentionally abstains more often than
// a full Lua interpreter, without treating user-defined require/mw as APIs.
fn binding_end(text: u8[:], ts: CodeToken[:], i: i64) -> i64 {
    var end = i + 1;
    while end < ts.len {
        if token_is(text, ts, end, ".") && end + 1 < ts.len && ts[end + 1].kind == CodeTokenKind.Word { end += 2; }
        else if token_is(text, ts, end, "[") && ts[end].mate > end { end = ts[end].mate + 1; }
        else { break; }
    }
    return end;
}
// A comma can continue an assignment's left-hand side. Treat a simple
// chain ending in '=' as a write even for earlier targets; uncertainty is
// deliberately an invalidation, never evidence of a stable binding.
fn lua_statement_start(text: u8[:], ts: CodeToken[:], i: i64, local_name: bool = false) -> bool {
    if i == 0 { return true; }
    let previous = code_raw(text, ts[i - 1]);
    if local_name && previous == "local" { return true; }
    for boundary in [";", "then", "do", "else", "repeat", "end"] { if previous == boundary { return true; } }
    if ts[i - 1].line >= ts[i].line { return false; }
    for continuation in ["=", ",", "(", "[", "{", ".", ":", "+", "-", "*", "/", "%", "^", "<", ">", "~",
        "and", "or", "not", "return", "if", "elseif", "while", "until", "in", "local"] {
        if previous == continuation { return false; }
    }
    return true;
}
fn lhs_assignment(text: u8[:], ts: CodeToken[:], start: i64, end: i64) -> i64 {
    var p = end;
    if token_is(text, ts, p, ",") {
        // Find an earlier simple target so a comma in a RHS/table
        // constructor does not turn a value reference into a mutation.
        var first = start;
        while first >= 2 && token_is(text, ts, first - 1, ",") {
            var j = first - 2;
            if token_is(text, ts, j, "]") && ts[j].mate > 0 { j = ts[j].mate - 1; }
            if ts[j].kind != CodeTokenKind.Word { return -1; }
            while j >= 2 && token_is(text, ts, j - 1, ".") && ts[j - 2].kind == CodeTokenKind.Word { j -= 2; }
            first = j;
        }
        if !lua_statement_start(text, ts, first, true) { return -1; }
    }
    while token_is(text, ts, p, ",") && p + 1 < ts.len && ts[p + 1].kind == CodeTokenKind.Word {
        p = binding_end(text, ts, p + 1);
    }
    return if token_is(text, ts, p, "=") && !token_is(text, ts, p + 1, "=") { p } else { -1 };
}

fn shadowed(text: u8[:], ts: CodeToken[:], name: u8[:]) -> bool {
    for t, i in ts {
        if t.kind != CodeTokenKind.Word { continue; }
        let value = code_raw(text, t);
        if value == name && !token_is(text, ts, i - 1, ".") && !token_is(text, ts, i - 1, ":") {
            let end = binding_end(text, ts, i);
            if lhs_assignment(text, ts, i, end) >= 0
                || token_is(text, ts, i - 1, "function") || token_is(text, ts, i - 1, "local")
                || token_is(text, ts, i - 1, "let") || token_is(text, ts, i - 1, "var") || token_is(text, ts, i - 1, "const") { return true; }
        }
        if value == "function" {
            var end = i + 1;
            while end < ts.len && (ts[end].kind == CodeTokenKind.Word || token_is(text, ts, end, ".") || token_is(text, ts, end, ":") || token_is(text, ts, end, "*")) { end++; }
            if token_is(text, ts, end, "(") && ts[end].mate > end {
                for p in end + 1..ts[end].mate { if token_is(text, ts, p, name) { return true; } }
            }
        } else if value == "local" || value == "for" || value == "let" || value == "var" || value == "const" {
            var end = i + 1;
            while end < ts.len && ts[end].kind == CodeTokenKind.Word {
                if token_is(text, ts, end, name) { return true; }
                if !token_is(text, ts, end + 1, ",") { break; }
                end += 2;
            }
        }
    }
    return false;
}
fn expression_end(text: u8[:], ts: CodeToken[:], stop: i64) -> bool {
    if stop < 0 { return false; }
    if stop >= ts.len { return true; }
    // A member selection, concatenation or subsequent call is a different
    // value. Restrict aliases to a complete simple RHS.
    if token_is(text, ts, stop, ".") || token_is(text, ts, stop, ":") || token_is(text, ts, stop, "(") ||
        token_is(text, ts, stop, "[") || token_is(text, ts, stop, "{") || token_is(text, ts, stop, "and") || token_is(text, ts, stop, "or") ||
        ts[stop].kind == CodeTokenKind.String { return false; }
    for op in ["+", "-", "*", "/", "%", "^", "<", ">", "=", "~", ","] {
        if token_is(text, ts, stop, op) { return false; }
    }
    return token_is(text, ts, stop, ";") || ts[stop].line > ts[stop - 1].line || token_is(text, ts, stop, "end") || token_is(text, ts, stop, "local");
}
fn cargo_binding(text: u8[:], ts: CodeToken[:], rhs: i64, require_shadow: bool, mw_shadow: bool) -> bool {
    if !mw_shadow && mw_cargo(text, ts, rhs) && expression_end(text, ts, rhs + 5) { return true; }
    if require_shadow { return false; }
    if expression_end(text, ts, cargo_require(text, ts, rhs)) { return true; }
    if rhs + 2 >= ts.len || ts[rhs].kind != CodeTokenKind.Word || !token_is(text, ts, rhs + 1, "and") { return false; }
    let first = cargo_require(text, ts, rhs + 2);
    return first >= 0 && token_is(text, ts, first, "or") && expression_end(text, ts, cargo_require(text, ts, first + 1));
}
fn cargo_aliases(text: u8[:], ts: CodeToken[:], aliases: dictionary<const u8[:], i64>&, require_shadow: bool, mw_shadow: bool) {
    for t, i in ts {
        if t.kind != CodeTokenKind.Word || token_is(text, ts, i - 1, ".") || token_is(text, ts, i - 1, ":") { continue; }
        let name = code_raw(text, t);
        let end = binding_end(text, ts, i);
        let written = lhs_assignment(text, ts, i, end) >= 0;
        if !written && !token_is(text, ts, i - 1, "function") { continue; }
        if aliases.contains(name) { aliases.insert(name, 0); continue; }
        let rhs = end + 1;
        let cargo = written && end == i + 1 && token_is(text, ts, end, "=") && token_is(text, ts, i - 1, "local") &&
            cargo_binding(text, ts, rhs, require_shadow, mw_shadow);
        aliases.insert(name, if cargo { 1 } else { 0 });
    }
    // An identically named function parameter or loop variable can hide an
    // alias. Abstain globally instead of guessing its lexical reach.
    for t, i in ts {
        if t.kind != CodeTokenKind.Word { continue; }
        if token_is(text, ts, i, "function") {
            var end = i + 1;
            while end < ts.len && (ts[end].kind == CodeTokenKind.Word || token_is(text, ts, end, ".") || token_is(text, ts, end, ":")) { end++; }
            if token_is(text, ts, end, "(") && ts[end].mate > end {
                for p in end + 1..ts[end].mate {
                    let name = code_raw(text, ts[p]);
                    if aliases.contains(name) { aliases.insert(name, 0); }
                }
            }
        } else if token_is(text, ts, i, "for") {
            var end = i + 1;
            while end < ts.len && ts[end].kind == CodeTokenKind.Word {
                let name = code_raw(text, ts[end]);
                if aliases.contains(name) { aliases.insert(name, 0); }
                if !token_is(text, ts, end + 1, ",") { break; }
                end += 2;
            }
        }
    }
}

fn selector_char(ch: u8) -> bool { return cident(ch) || ch == '-'; }
fn selector_name(name: u8[:]) -> bool {
    return name.len > 0 && name.len <= 255 && !cdigit(name[0]) && all(name) { selector_char(it) };
}
fn code_classes(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, line: i64, raw: u8[:]) {
    for name in words(raw) { if selector_name(name) { code_link(f, e, s, line, "uses_class", "CSSClass", name, "candidate"); } }
}
fn scan_lua(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:]) {
    var defs = CodeDefs {};
    var locals = LuaLocals {};
    index_lua_locals(locals, text, ts);
    literal_definitions(text, ts, defs, locals);
    let require_shadow = shadowed(text, ts, "require");
    let mw_shadow = shadowed(text, ts, "mw");
    var aliases = dictionary<const u8[:], i64> {};
    cargo_aliases(text, ts, aliases, require_shadow, mw_shadow);
    local_readonly(locals, text, ts, aliases, require_shadow, mw_shadow);
    scan_lua_exports(f, e, s, text, ts, locals);
    for token, i in ts {
        if token.kind != CodeTokenKind.Word { continue; }
        let value = code_raw(text, token);
        var relation: const u8[:] = "";
        var call = -1;
        if value == "require" && !token_is(text, ts, i - 1, ".") && !token_is(text, ts, i - 1, ":") {
            relation = "requires"; call = i + 1;
        } else if value == "mw" && token_is(text, ts, i + 1, ".") && i + 2 < ts.len && !token_is(text, ts, i - 1, ".") {
            if token_is(text, ts, i + 2, "loadData") { relation = "loads_data"; call = i + 3; }
            else if token_is(text, ts, i + 2, "loadJsonData") { relation = "loads_json_data"; call = i + 3; }
        }
        if call >= 0 {
            let args = code_call(text, ts, call, true);
            if args.len > 0 {
                let name = literal_expr(text, ts, args[0]);
                let module = if relation == "loads_json_data" { normalize_json_data(name) } else { normalize_module(name) };
                let binding_shadow = if relation == "requires" { require_shadow } else { mw_shadow };
                if module.len > 0 && !binding_shadow { code_link(f, e, s, token.line, relation, "Page", module); }
                else if !(relation == "requires" && name == "strict") {
                    code_unknown(f, e, s, token.line, relation, code_expression(text, ts, args[0]));
                }
            }
        }
        let alias = cargo_alias_at(locals, text, ts, i, aliases, require_shadow, mw_shadow);
        let native = mw_cargo(text, ts, i);
        if native && mw_shadow {
            let args = code_call(text, ts, i + 7, true);
            if args.len > 0 { code_unknown(f, e, s, token.line, "cargo_binding", code_expression(text, ts, args[0])); }
            continue;
        }
        if native || alias {
            let member = if native { i + 6 } else { i + 2 };
            if member < ts.len && token_is(text, ts, member - 1, ".") {
                let method = code_raw(text, ts[member]);
                let args = code_call(text, ts, member + 1, true);
                let certainty = if native { "direct" } else { "candidate" };
                if method == "query" { lua_query(f, e, s, text, ts, defs, locals, args, token.line, certainty); }
                else if method == "table_query" && args.len > 0 {
                    let main = code_value(text, ts, args[0], "main_table");
                    let name = literal_expr(text, ts, main);
                    if cidentifier(name) {
                        var tables: QueryTable[>..] = [];
                        table_list(f, e, s, name, ts[main.first].line, "candidate", tables);
                        let unique = code_value(text, ts, args[0], "row_unique_fields");
                        if unique.first >= 0 && token_is(text, ts, unique.first, "{") && ts[unique.first].mate == unique.end - 1 {
                            for field in code_args(text, ts, unique.first + 1, unique.end - 1) {
                                let key = literal_expr(text, ts, field);
                                if key.len > 0 { field_list(f, e, s, tables, key, ts[field.first].line, "candidate"); }
                            }
                        }
                    } else { code_unknown(f, e, s, token.line, "cargo_tables", code_expression(text, ts, args[0])); }
                } else if method == "store" { lua_store(f, e, s, text, ts, defs, locals, args, token.line, certainty); }
                else if method == "declare" || method == "declare_factory" {
                    lua_schema(f, e, s, text, ts, defs, locals, args, token.line, method == "declare_factory", certainty);
                } else if method == "attach" && args.len > 0 {
                    let name = literal_expr(text, ts, args[0]);
                    if cidentifier(name) { code_link(f, e, s, token.line, "attaches", "CargoTable", name, certainty); }
                    else { code_unknown(f, e, s, token.line, "cargo_attach", code_expression(text, ts, args[0])); }
                }
            }
        }
        if value == "callParserFunction" && token_is(text, ts, i - 1, ":") {
            let args = code_call(text, ts, i + 1, true);
            if args.len >= 2 {
                let name = literal_expr(text, ts, args[0]);
                if name == "#cargo_store:" || name == "#cargo_declare:" || name == "#cargo_attach:" {
                    // The actual wrapper may receive a dynamic map. Preserve
                    // that unresolved callsite rather than inventing a table.
                    let operation = name[1..name.len - 1];
                    let frame = !mw_shadow && token_is(text, ts, i - 6, "mw") && !token_is(text, ts, i - 7, ".")
                        && token_is(text, ts, i - 5, ".") && token_is(text, ts, i - 4, "getCurrentFrame")
                        && token_is(text, ts, i - 3, "(") && token_is(text, ts, i - 2, ")");
                    if !frame { code_unknown(f, e, s, token.line, "cargo_binding", code_expression(text, ts, args[1])); continue; }
                    if operation == "cargo_declare" { lua_schema(f, e, s, text, ts, defs, locals, args[1..], token.line, false, "candidate"); }
                    else if operation == "cargo_store" { lua_store(f, e, s, text, ts, defs, locals, args[1..], token.line, "candidate"); }
                    else { code_unknown(f, e, s, token.line, operation, code_expression(text, ts, args[1])); }
                }
            }
        }
        if value == "addClass" && token_is(text, ts, i - 1, ":") {
            let args = code_call(text, ts, i + 1, true);
            if args.len > 0 { code_classes(f, e, s, token.line, literal_expr(text, ts, args[0])); }
        }
    }
}

// Conservative CSS selector identities, not computed style analysis.
// Ignore strings, attribute selector contents, decimal values and comments.
fn css_names(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, raw: u8[:], base_line: i64, owns: bool) {
    var line = base_line;
    if starts_with(trim(raw), "@") { return; }
    var p = 0; var brackets = 0;
    while p < raw.len {
        let start = p; let c = raw[p]; p++;
        if c == '\n' { line++; }
        if c == '\'' || c == '"' {
            let end = sql_quotes(raw, start);
            for ch in raw[p..end] { if ch == '\n' { line++; } }
            p = end; continue;
        }
        if c == '[' { brackets++; continue; }
        if c == ']' { brackets = max(0, brackets - 1); continue; }
        if brackets > 0 || (c != '.' && c != '#') || (start > 0 && raw[start - 1] == '\\') { continue; }
        let begin = p;
        while p < raw.len && selector_char(raw[p]) { p++; }
        let name = raw[begin..p];
        if !selector_name(name) || p < raw.len && (raw[p] == '\\' || raw[p] >= 128) { continue; }
        let kind = if c == '.' { "CSSClass" } else { "CSSId" };
        if owns { code_owned(f, e, s, line, kind, name, "styled_by", "Page", s.title, "candidate"); }
        else { code_link(f, e, s, line, if c == '.' { "uses_class" } else { "uses_id" }, kind, name, "candidate"); }
    }
}
fn scan_css(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:]) {
    var clean = str(text);
    var p = 0;
    while p < clean.len {
        let ch = clean[p];
        if ch == '\'' || ch == '"' { p = sql_quotes(clean, p); continue; }
        if starts_with(clean[p..], "/*") {
            let end = find(clean[p + 2..], "*/");
            let stop = if end < 0 { clean.len } else { p + end + 4 };
            for i in p..stop { if clean[i] != '\n' { clean[i] = ' '; } }
            p = stop; continue;
        }
        p++;
    }
    var start = 0; var line = 1; var first_line = 1;
    var parens = 0; var brackets = 0;
    p = 0;
    while p < clean.len {
        let ch = clean[p];
        if ch == '\'' || ch == '"' {
            let stop = sql_quotes(clean, p);
            for c in clean[p..stop] { if c == '\n' { line++; } }
            p = stop; continue;
        }
        if ch == '\n' { line++; }
        if ch == '(' { parens++; } else if ch == ')' { parens = max(0, parens - 1); }
        else if ch == '[' { brackets++; } else if ch == ']' { brackets = max(0, brackets - 1); }
        else if parens == 0 && brackets == 0 && (ch == '{' || ch == '}' || ch == ';') {
            if ch == '{' {
                let prelude = trim(clean[start..p]);
                // Skip declarations carrying custom-property token blocks;
                // selectors are candidates, never a proof of matching DOM.
                if !starts_with(prelude, "--") { css_names(f, e, s, clean[start..p], first_line, true); }
            }
            start = p + 1; first_line = line;
        }
        p++;
    }
}
fn module_name(name: u8[:]) -> bool {
    return name.len > 0 && name.len <= 255 && all(name) { selector_char(it) || it == '.' };
}
fn scan_js(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:]) {
    let mw_shadow = shadowed(text, ts, "mw");
    for token, i in ts {
        if token.kind != CodeTokenKind.Word { continue; }
        let value = code_raw(text, token);
        if value == "mw" && token_is(text, ts, i + 1, ".") && token_is(text, ts, i + 2, "loader") && token_is(text, ts, i + 3, ".")
            && (token_is(text, ts, i + 4, "using") || token_is(text, ts, i + 4, "load")) {
            let args = code_call(text, ts, i + 5, false);
            if args.len > 0 {
                let arg = args[0];
                let is_array = token_is(text, ts, arg.first, "[") && ts[arg.first].mate == arg.end - 1;
                var values: CodeRange[>..] = [];
                if is_array { values.append(code_args(text, ts, arg.first + 1, arg.end - 1)); } else { values.push(arg); }
                for v in values {
                    let name = literal_expr(text, ts, v);
                    if module_name(name) && !mw_shadow { code_link(f, e, s, ts[v.first].line, "loads_module", "ResourceLoader", name, "candidate"); }
                    else { code_unknown(f, e, s, ts[v.first].line, "loads_module", code_expression(text, ts, v)); }
                }
            }
        } else if (value == "addClass" || value == "removeClass" || value == "toggleClass") && token_is(text, ts, i - 1, ".") {
            let args = code_call(text, ts, i + 1, false);
            if args.len > 0 { code_classes(f, e, s, token.line, literal_expr(text, ts, args[0])); }
        } else if (value == "$" || value == "jQuery" || (value == "find" || value == "closest" || value == "filter" || value == "is") && token_is(text, ts, i - 1, ".")) {
            let args = code_call(text, ts, i + 1, false);
            if args.len > 0 {
                let selector = literal_expr(text, ts, args[0]);
                if !contains(selector, '<') { css_names(f, e, s, selector, token.line, false); }
            }
        } else if (value == "querySelector" || value == "querySelectorAll" || value == "getElementById") && token_is(text, ts, i - 1, ".") {
            let args = code_call(text, ts, i + 1, false);
            if args.len > 0 {
                let name = literal_expr(text, ts, args[0]);
                if value == "getElementById" {
                    if selector_name(name) { code_link(f, e, s, token.line, "uses_id", "CSSId", name, "candidate"); }
                } else { css_names(f, e, s, name, ts[args[0].first].line, false); }
            }
        }
    }
}

struct WikiPart { start: i64, end: i64, line: i64 }
fn wiki_part(text: u8[:], part: WikiPart) -> const u8[:] { return trim(text[part.start..part.end]); }

// This lane handles only Cargo parser functions. Ignore literal/comment
// regions when locating invocations and delimiters; other wiki dependencies
// belong to the markup extractor.
fn cargo_literal_end(text: u8[:], at: i64) -> i64 {
    let end = wiki_opaque(text, at, true);
    return if end < 0 { at } else { min(end, text.len) };
}

fn cargo_parts(text: u8[:], at: i64, first: i64) -> WikiPart[>..] {
    var line = first;
    var parts: WikiPart[>..] = [];
    var stack: u8[>..<]      = [];
    var start = at; var first_line = line; var p = at;
    while p < text.len {
        let ch = text[p];
        if ch == '<' {
            let stop = cargo_literal_end(text, p);
            if stop > p {
                for c in text[p..stop] { if c == '\n' { line++; } }
                p = stop; continue;
            }
        }
        if stack.len > 128 { parts.clear(); return parts; }
        let top = if stack.len > 0 { stack[stack.len - 1] } else { 0 };
        if starts_with(text[p..], "{{{") { stack.push(3); p += 3; }
        else if starts_with(text[p..], "{{") { stack.push(2); p += 2; }
        else if starts_with(text[p..], "[[") { stack.push(1); p += 2; }
        else if top == 1 && starts_with(text[p..], "]]") { stack.pop_n(1); p += 2; }
        else if top == 3 && starts_with(text[p..], "}}}") { stack.pop_n(1); p += 3; }
        else if starts_with(text[p..], "}}") && (top == 0 || top == 2) {
            if top == 0 { parts.push(WikiPart { start, p, first_line }); return parts; }
            stack.pop_n(1); p += 2;
        } else {
            if ch == '|' && top == 0 {
                parts.push(WikiPart { start, p, first_line }); start = p + 1; first_line = line;
            }
            if ch == '\n' { line++; }
            p++;
        }
    }
    parts.clear();
    return parts;
}
fn cargo_parameter(text: u8[:], parts: WikiPart[:], key: u8[:]) -> WikiPart {
    var result = WikiPart { -1, -1, 0 };
    for part in parts {
        let label, value, ok = split_once(text[part.start..part.end], '=');
        if ok && code_fold(trim(label)) == key {
            // Duplicate parameters are ambiguous source evidence, so do not
            // promote a guessed winner to a dependency.
            if result.line != 0 { return WikiPart { -1, -1, -1 }; }
            result = WikiPart { part.start + label.len + 1, part.end, part.line };
        }
    }
    return result;
}
fn part_value(text: u8[:], p: WikiPart) -> const u8[:] {
    return if p.start >= 0 { wiki_part(text, p) } else { "" };
}
fn code_wiki_query(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], parts: WikiPart[:], line: i64, passive: bool) {
    var tables: QueryTable[>..] = [];
    let source = cargo_parameter(text, parts, if passive { "q_tables" } else { "tables" });
    let certainty = if passive { "candidate" } else { "direct" };
    // This exact invocation contract was checked against the saved
    // Module:Passive skill table: it fixes main_table='passive_skills'.
    if passive { table_list(f, e, s, "passive_skills", line, certainty, tables); }
    let raw = part_value(text, source);
    if raw.len > 0 { table_list(f, e, s, raw, source.line, certainty, tables); }
    else if source.line < 0 || !passive { code_unknown(f, e, s, line, "cargo_tables", "missing or ambiguous table argument"); }
    let fields = cargo_parameter(text, parts, if passive { "q_fields" } else { "fields" });
    if fields.start >= 0 { field_list(f, e, s, tables, part_value(text, fields), fields.line, certainty); }
    for key in ["where", "join on", "join", "group by", "groupby", "order by", "orderby", "having"] {
        let param_name: u8[>..] = if passive { str("q_", key) } else { str(key) };
        let param = cargo_parameter(text, parts, param_name);
        if param.start < 0 { continue; }
        let expression = part_value(text, param);
        let dynamic = find(expression, "{{");
        if dynamic >= 0 {
            qualified_fields(f, e, s, tables, expression[..dynamic], param.line);
            code_unknown(f, e, s, param.line, "cargo_condition", expression[dynamic..]);
        } else { qualified_fields(f, e, s, tables, expression, param.line); }
    }
}
fn code_wiki_cargo(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:]) {
    var at = 0; var line = 1;
    while at < text.len {
        if text[at] == '<' {
            let end = cargo_literal_end(text, at);
            if end > at {
                for ch in text[at..end] { if ch == '\n' { line++; } }
                at = end; continue;
            }
        }
        if starts_with(text[at..], "{{{") { at += 3; continue; }
        if starts_with(text[at..], "{{") {
            var end = at + 2;
            while end < text.len && end - at < 128 && (cspace(text[end]) || cident(text[end]) || text[end] == '#') { end++; }
            if end < text.len && text[end] == ':' {
                let operation = code_fold(trim(text[at + 2..end]));
                if operation == "#cargo_query" || operation == "#cargo_declare" || operation == "#cargo_store" || operation == "#cargo_attach" || operation == "#invoke" {
                    let parts = cargo_parts(text, end + 1, line);
                    if parts.len > 0 {
                        if operation == "#cargo_query" { code_wiki_query(f, e, s, text, parts, line, false); }
                        else if operation == "#invoke" {
                            if parts.len >= 2 && code_fold(wiki_part(text, parts[0])) == "passive skill table"
                                && wiki_part(text, parts[1]) == "passive_skill_table" {
                                code_wiki_query(f, e, s, text, parts[2..], line, true);
                            }
                        } else {
                            let name = cargo_parameter(text, parts, "_table");
                            let table = part_value(text, name);
                            if cidentifier(table) {
                                if operation == "#cargo_declare" { owned_table(f, e, s, name.line, table, "direct"); }
                                else { code_link(f, e, s, name.line, if operation == "#cargo_attach" { "attaches" } else { "stores" }, "CargoTable", table); }
                                if operation != "#cargo_attach" {
                                    for part in parts {
                                        let k, v, ok = split_once(wiki_part(text, part), '=');
                                        let field = trim(k);
                                        if !ok || field == "_table" || !cidentifier(field) { continue; }
                                        if operation == "#cargo_declare" { owned_field(f, e, s, part.line, table, field, "direct"); }
                                        else {
                                            let value = trim(v);
                                            if value.len > 0 {
                                                populated_field(f, e, s, part.line, table, field, "direct");
                                            } else {
                                                code_link(f, e, s, part.line, "writes_field", "CargoField", str(table, ".", field));
                                            }
                                        }
                                    }
                                }
                            } else { code_unknown(f, e, s, line, operation[1..], if table.len > 0 { table } else { "missing or ambiguous _table argument" }); }
                        }
                    }
                }
            }
        }
        if text[at] == '\n' { line++; }
        at++;
    }
}

fn scan_code(f: profiling::Facts&, evidence: u8[>..]&, title: u8[:], revision: i64, text: u8[:], model: u8[:] = "") -> bool {
    if !code_safe(title) || revision <= 0 || text.len > 0x7ffffff0 { return false; }
    let s = CodeSource { title, revision };
    let folded = code_fold(title);
    let css = model == "css" || model.len == 0 && ends_with(folded, ".css");
    let js = model == "javascript" || model.len == 0 && ends_with(folded, ".js");
    let lua = model == "Scribunto" || model.len == 0 && starts_with(folded, "module:") && !ends_with(folded, "/doc") && !ends_with(folded, ".json");
    if css { scan_css(f, evidence, s, text); }
    else if lua || js {
        var tokens: CodeToken[>..] = [];
        code_tokens(text, lua, tokens);
        if lua { scan_lua(f, evidence, s, text, tokens); }
        else { scan_js(f, evidence, s, text, tokens); }
    } else if model == "wikitext" || model.len == 0 && !ends_with(folded, ".json") {
        code_wiki_cargo(f, evidence, s, text);
    }
    return true;
}
