namespace maintainer;
import std;
import dictionary;
import profiling from "../profiling";

// This deliberately small Lua lexical index is not an interpreter. It only
// recognizes literal locals in a single function and dominating block,
// abstaining when their value can escape or be reassigned before a use.
enum LuaScopeKind { Root, Function, Branch, Loop, Block, Repeat }
struct LuaScope { parent: i32, fn_scope: i32, kind: LuaScopeKind, pending: bool = false, ended: i32 = -1 }
struct LuaBinding { prev: i32, scope: i32, visible: i32, name_token: i32, init: CodeRange }
root struct LuaLocals {
    scopes:       LuaScope[>..]                = [],
    owner:        i32[>..]                     = [],
    names:        dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    bindings:     LuaBinding[>..]              = [],
    reads:        bool[>..]                    = [],
    declarations: bool[>..]                    = [],
    uncertain:    bool[>..]                    = [],
    inserts:      i32[>..]                     = [],
    valid:        bool                         = true,
}
fn lua_open(a: LuaLocals&, parent: i32, kind: LuaScopeKind, pending: bool = false) -> i32 {
    let id = a.scopes.len as i32;
    a.scopes.push(LuaScope { parent, if kind == LuaScopeKind.Function { id } else { a.scopes[parent].fn_scope }, kind, pending });
    return id;
}
fn lua_bind(a: LuaLocals&, text: u8[:], ts: CodeToken[:], i: i64, scope: i32, visible: i64, init: CodeRange = CodeRange { -1, -1 }) {
    a.declarations[i] = true;
    let name = code_raw(text, ts[i]);
    let prev = a.names.get(name);
    let id = a.bindings.len as i32;
    a.bindings.push(LuaBinding { if prev { prev } else { -1 }, scope, visible as i32, i as i32, init });
    a.names.insert(name, id);
}
fn literal_initializer(text: u8[:], ts: CodeToken[:], i: i64) -> CodeRange {
    if i >= ts.len { return CodeRange { -1, -1 }; }
    let end = if token_is(text, ts, i, "{") && ts[i].mate > i { ts[i].mate + 1 as i64 }
              else if ts[i].kind == CodeTokenKind.String { i + 1 } else { -1 };
    return if end > i && expression_end(text, ts, end) { CodeRange { i, end } } else { CodeRange { -1, -1 } };
}
fn index_lua_locals(a: LuaLocals&, text: u8[:], ts: CodeToken[:]) {
    a.scopes.push(LuaScope { -1, 0, LuaScopeKind.Root, false });
    a.declarations.resize(ts.len, false);
    a.uncertain.resize(ts.len, false);
    var scope: i32 = 0;
    for t, i in ts {
        a.owner.push(scope);
        if t.kind != CodeTokenKind.Word { continue; }
        let name = code_raw(text, t);
        if name == "function" {
            scope = lua_open(a, scope, LuaScopeKind.Function);
            var p = i + 1;
            while p < ts.len && (ts[p].kind == CodeTokenKind.Word || token_is(text, ts, p, ".") || token_is(text, ts, p, ":")) { p++; }
            if token_is(text, ts, p, "(") && ts[p].mate > p {
                for arg in code_args(text, ts, p + 1, ts[p].mate) {
                    if arg.end == arg.first + 1 && ts[arg.first].kind == CodeTokenKind.Word { lua_bind(a, text, ts, arg.first, scope, ts[p].mate + 1); }
                }
            } else { a.valid = false; }
        } else if name == "if" { scope = lua_open(a, scope, LuaScopeKind.Branch); }
        else if name == "elseif" || name == "else" {
            if a.scopes[scope].kind != LuaScopeKind.Branch { a.valid = false; continue; }
            a.scopes[scope].ended = i as i32;
            scope = lua_open(a, a.scopes[scope].parent, LuaScopeKind.Branch);
        } else if name == "while" || name == "for" {
            scope = lua_open(a, scope, LuaScopeKind.Loop, true);
            if name == "for" {
                var j = i + 1;
                while j < ts.len && ts[j].kind == CodeTokenKind.Word {
                    lua_bind(a, text, ts, j, scope, j);
                    if !token_is(text, ts, j + 1, ",") { break; }
                    j += 2;
                }
            }
        } else if name == "repeat" { scope = lua_open(a, scope, LuaScopeKind.Repeat); }
        else if name == "do" {
            if a.scopes[scope].kind == LuaScopeKind.Loop && a.scopes[scope].pending { a.scopes[scope].pending = false; }
            else { scope = lua_open(a, scope, LuaScopeKind.Block); }
        } else if name == "end" || name == "until" {
            if scope == 0 || (name == "until") != (a.scopes[scope].kind == LuaScopeKind.Repeat) { a.valid = false; continue; }
            a.scopes[scope].ended = i as i32;
            if name == "until" {
                // Until's condition still sees repeat-local bindings. Rather
                // than guess a multiline expression's lexical boundary,
                // abstain within its tokens (including balanced calls).
                var p = i + 1;
                while p < ts.len {
                    if ts[p].mate > p {
                        let close = ts[p].mate;
                        for j in p..close + 1 { a.uncertain[j] = true; }
                        p = close;
                    } else { a.uncertain[p] = true; }
                    if p + 1 >= ts.len { break; }
                    let op = code_raw(text, ts[p]); let next = code_raw(text, ts[p + 1]);
                    if ts[p + 1].line > ts[p].line && op != "and" && op != "or" && next != "and" && next != "or"
                        && !contains("+-*/%^<>=~.:(,[", if op.len == 1 { op[0] } else { 0 }) && !contains("+-*/%^<>=~.:(,[", if next.len == 1 { next[0] } else { 0 }) { break; }
                    if token_is(text, ts, p + 1, ";") { break; }
                    p++;
                }
            }
            scope = a.scopes[scope].parent;
        } else if name == "local" {
            var j = i + 1;
            if token_is(text, ts, j, "function") {
                if j + 1 < ts.len && ts[j + 1].kind == CodeTokenKind.Word { lua_bind(a, text, ts, j + 1, scope, j + 1); }
                continue;
            }
            if j < ts.len && ts[j].kind == CodeTokenKind.Word && token_is(text, ts, j + 1, "=") {
                let init = literal_initializer(text, ts, j + 2);
                lua_bind(a, text, ts, j, scope, if init.first >= 0 { init.end } else { j + 2 }, init);
            } else {
                while j < ts.len && ts[j].kind == CodeTokenKind.Word {
                    lua_bind(a, text, ts, j, scope, j + 1);
                    if !token_is(text, ts, j + 1, ",") { break; }
                    j += 2;
                }
            }
        }
    }
    a.valid = a.valid && scope == 0;
    a.reads.resize(ts.len, false);
    a.inserts.resize(ts.len, -1);
}
fn scope_contains(a: LuaLocals&, outer: i32, inner: i32) -> bool {
    var p = inner;
    while p >= 0 { if p == outer { return true; } p = a.scopes[p].parent; }
    return false;
}
fn binding_at(a: LuaLocals&, text: u8[:], ts: CodeToken[:], i: i64) -> i32 {
    if !a.valid || i < 0 || i >= ts.len || ts[i].kind != CodeTokenKind.Word { return -1; }
    let hit = a.names.get(code_raw(text, ts[i]));
    if !hit { return -1; }
    var id: i32 = hit;
    while id >= 0 {
        let binding = a.bindings[id];
        if binding.visible <= i && scope_contains(a, binding.scope, a.owner[i]) { return id; }
        id = binding.prev;
    }
    return -1;
}
fn local_id(a: LuaLocals&, text: u8[:], ts: CodeToken[:], r: CodeRange) -> i32 {
    if r.first < 0 || r.end != r.first + 1 || r.first >= a.uncertain.len || a.uncertain[r.first] { return -1; }
    let id = binding_at(a, text, ts, r.first);
    if id < 0 || a.scopes[a.bindings[id].scope].fn_scope != a.scopes[a.owner[r.first]].fn_scope { return -1; }
    return id;
}
fn cargo_alias_at(a: LuaLocals&, text: u8[:], ts: CodeToken[:], i: i64, aliases: dictionary<const u8[:], i64>&, require_shadow: bool, mw_shadow: bool) -> bool {
    let candidate = aliases.get(code_raw(text, ts[i]));
    if !candidate || candidate != 1 { return false; }
    let id = binding_at(a, text, ts, i);
    if id < 0 { return false; }
    let declaration = a.bindings[id].name_token;
    return token_is(text, ts, declaration - 1, "local") && token_is(text, ts, declaration + 1, "=")
        && cargo_binding(text, ts, declaration + 2, require_shadow, mw_shadow);
}
fn local_readonly(a: LuaLocals&, text: u8[:], ts: CodeToken[:], aliases: dictionary<const u8[:], i64>&, require_shadow: bool, mw_shadow: bool) {
    let table_shadow = shadowed(text, ts, "table");
    for t, i in ts {
        if t.kind != CodeTokenKind.Word || token_is(text, ts, i - 1, ".") || token_is(text, ts, i - 1, ":") { continue; }
        let native = mw_cargo(text, ts, i) && !mw_shadow;
        let alias = cargo_alias_at(a, text, ts, i, aliases, require_shadow, mw_shadow);
        if native || alias {
            let at = if native { i + 6 } else { i + 2 };
            if token_is(text, ts, at, "query") && token_is(text, ts, at - 1, ".") {
                // The verified wiki Cargo wrapper copies its fields/conditions;
                // native query also consumes (rather than updates) its args.
                for arg in code_call(text, ts, at + 1, true) {
                    if arg.end == arg.first + 1 && ts[arg.first].kind == CodeTokenKind.Word { a.reads[arg.first] = true; }
                }
            }
        } else if !table_shadow && lua_statement_start(text, ts, i) && token_is(text, ts, i, "table") && token_is(text, ts, i + 1, ".") && token_is(text, ts, i + 2, "insert") {
            let args = code_call(text, ts, i + 3, true);
            if (args.len == 2 || args.len == 3) && args[0].end == args[0].first + 1 && ts[args[0].first].kind == CodeTokenKind.Word {
                let value = args[args.len - 1];
                // Only an insertion of a literal string is usable; a dynamic
                // insertion is not an inferred member of the resulting list.
                let literal_position = (args.len == 2 || trim(code_expression(text, ts, args[1])) == "1")
                    && token_is(text, ts, i + 3, "(") && expression_end(text, ts, ts[i + 3].mate + 1);
                a.inserts[args[0].first] = if literal_position && literal_expr(text, ts, value).len > 0 { value.first as i32 } else { -2 };
            }
        }
    }
}

fn local_unchanged(a: LuaLocals&, text: u8[:], ts: CodeToken[:], id: i32, at: i64, key: u8[:], allow_inserts: bool, additions: CodeRange[>..]&, immediate_store: bool = false) -> bool {
    if id < 0 { return false; }
    let binding = a.bindings[id];
    let name = code_raw(text, ts[binding.name_token]);
    for i in binding.visible..at {
        if a.declarations[i] || !token_is(text, ts, i, name) || token_is(text, ts, i - 1, ".") || token_is(text, ts, i - 1, ":") || binding_at(a, text, ts, i) != id { continue; }
        let end = binding_end(text, ts, i);
        if token_is(text, ts, end, "=") && !token_is(text, ts, end + 1, "=") {
            // Different explicitly named keys cannot overwrite this field.
            if key.len > 0 && end == i + 3 && token_is(text, ts, i + 1, ".") && !token_is(text, ts, i + 2, key) { continue; }
            return false;
        }
        // Reads through a known member are harmless; an unknown bare
        // occurrence can alias or escape the local into arbitrary code.
        if end > i + 1 && !token_is(text, ts, end, "(") && !token_is(text, ts, end, ":") && !token_is(text, ts, end, ",") { continue; }
        if a.reads[i] || token_is(text, ts, i - 1, "#") { continue; }
        if immediate_store && token_is(text, ts, i - 1, "=") && a.owner[i] == a.owner[at] {
            let next = if token_is(text, ts, i + 1, ";") { i + 2 } else { i + 1 };
            if binding_end(text, ts, next) == at - 1 && token_is(text, ts, at - 2, "store") && token_is(text, ts, at - 1, "(") { continue; }
        }
        if allow_inserts && a.inserts[i] >= 0 && scope_contains(a, a.owner[i], a.owner[at]) {
            let value = a.inserts[i];
            additions.push(CodeRange { value, value + 1 });
            continue;
        }
        return false;
    }
    return true;
}
fn local_value(a: LuaLocals&, text: u8[:], ts: CodeToken[:], r: CodeRange, key: u8[:] = "", immediate_store: bool = false) -> CodeRange {
    let id = local_id(a, text, ts, r);
    if id < 0 { return CodeRange { -1, -1 }; }
    var ignored: CodeRange[>..] = [];
    if !local_unchanged(a, text, ts, id, r.first, key, false, ignored, immediate_store) { return CodeRange { -1, -1 }; }
    return a.bindings[id].init;
}
fn local_source(a: LuaLocals&, text: u8[:], ts: CodeToken[:], r: CodeRange, additions: CodeRange[>..]&) -> CodeRange {
    let id = local_id(a, text, ts, r);
    if id < 0 || !local_unchanged(a, text, ts, id, r.first, "", true, additions) {
        additions.clear(); return CodeRange { -1, -1 };
    }
    return a.bindings[id].init;
}

// A simple returned local export table gives an exact Scribunto lookup key.
// We deliberately omit factory/dynamic values and duplicate/overwritten
// exports; dotted members beyond the first key are not #invoke names.
struct LuaExport { line: i64, function_value: bool }
fn export_record(rows: dictionary<const u8[:], LuaExport>&, names: const u8[:][>..]&, field: u8[:], line: i64, function_value: bool) {
    if !cidentifier(field) { return; }
    let old = rows.get(field);
    if old { old.function_value = false; return; }
    rows.insert(field, LuaExport { line, function_value });
    names.push(field);
}
fn scan_lua_exports(f: profiling::Facts&, e: u8[>..]&, s: CodeSource, text: u8[:], ts: CodeToken[:], a: LuaLocals&) {
    if !a.valid || ts.len < 3 { return; }
    var end = ts.len;
    if token_is(text, ts, end - 1, ";") { end--; }
    let returned = end - 1;
    if returned < 1 || !token_is(text, ts, returned - 1, "return") || a.owner[returned] != 0 { return; }
    let id = binding_at(a, text, ts, returned);
    if id < 0 { return; }
    let binding = a.bindings[id];
    let init = binding.init;
    if binding.scope != 0 || !token_is(text, ts, init.first, "{") { return; }
    let table = code_raw(text, ts[returned]);
    var rows = dictionary<const u8[:], LuaExport> {};
    var names: const u8[:][>..] = [];
    // Initial literal table entries can conflict with later assignments.
    for field in code_args(text, ts, init.first + 1, init.end - 1) {
        if field.end > field.first + 2 && token_is(text, ts, field.first + 1, "=") {
            export_record(rows, names, code_raw(text, ts[field.first]), ts[field.first].line, false);
        } else { return; }
    }
    for i in init.end..returned {
        if ts[i].kind != CodeTokenKind.Word || token_is(text, ts, i - 1, ".") || token_is(text, ts, i - 1, ":") { continue; }
        if token_is(text, ts, i, "return") && a.scopes[a.owner[i]].fn_scope == 0 && i != returned - 1 { return; }
        if !token_is(text, ts, i, table) || binding_at(a, text, ts, i) != id { continue; }
        if token_is(text, ts, i + 1, "[") {
            // An unrecognized computed key may replace any function.
            let stop = binding_end(text, ts, i);
            if lhs_assignment(text, ts, i, stop) >= 0 { return; }
            continue;
        }
        if !token_is(text, ts, i + 1, ".") || i + 2 >= ts.len { return; } // rebound or escaped table
        let key = code_raw(text, ts[i + 2]);
        if token_is(text, ts, i - 1, "function") && token_is(text, ts, i + 3, "(") {
            export_record(rows, names, key, ts[i - 1].line, a.owner[i - 1] == 0);
        } else if lhs_assignment(text, ts, i, i + 3) >= 0 {
            let rhs = i + 4;
            var direct = false;
            if a.owner[i] == 0 && token_is(text, ts, i + 3, "=") && token_is(text, ts, rhs, "function") && rhs + 1 < ts.len {
                let body = a.scopes[a.owner[rhs + 1]];
                direct = body.kind == LuaScopeKind.Function && body.ended >= rhs + 1 && expression_end(text, ts, body.ended + 1);
            }
            export_record(rows, names, key, ts[i].line, direct);
        }
    }
    let module = normalize_module(s.title);
    if module.len == 0 { return; }
    for name in names {
        let record = rows.get(name);
        if record && record.function_value {
            code_owned(f, e, s, record.line, "LuaFunction", str(module, "#", name), "declared_by", "Page", s.title, "direct");
        }
    }
}
