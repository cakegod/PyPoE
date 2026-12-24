import std;
import os;
import json;
import regex;
import .selection.selection;

struct RowOptions {
    alternate: bool        = false,
    start:     i64         = 0, stop: i64 = 0,
    domain:    const u8[:] = "", generation: const u8[:] = "", mode: const u8[:] = "",
}

fn validate_selection(r: WikiRequest&, rows: RowOptions&, filters: bool, has_re_id: bool) {
    let route = str(r.topic, " export");
    let has_rows = rows.start != 0 || rows.stop != 0;
    if r.names.len > 0 && (r.ids.len > 0 || has_rows || r.every) {
        usage(route, "Use names or a selection flag, not both");
    }
    if has_rows && (rows.start < 0 || rows.start >= rows.stop) {
        usage(route, "--rows needs 0 <= START < STOP");
    }
    if r.every && (filters || has_re_id) {
        usage(route, "Filters select matching records directly; remove --all");
    }
    if filters && (r.names.len > 0 || r.ids.len > 0 || has_rows) {
        usage(route, "These filters cannot be combined with names, --id or --rows");
    }
    if !(filters || r.filter.len > 0 || r.names.len > 0 || r.ids.len > 0 || has_rows || r.every) {
        usage(route, "Give a name or choose a selection such as --id, --rows or --all");
    }
}

fn check_rows(r: WikiRequest&, rows: RowOptions&) {
    let route = str(r.topic, " export");
    if rows.mode.len > 0 && r.game_id == 2 { usage(route, "--game-mode is not available for PoE 2"); }
    let filters = r.filter.len + rows.domain.len + rows.generation.len + rows.mode.len > 0;
    validate_selection(r, rows, filters, r.filter.len > 0);
}

fn mod_choice(names: const u8[:][:], raw: u8[:], option: u8[:]) -> i64 {
    let code = game::mod_code(names, raw);
    if code >= 0 { return code; }
    var choices: u8[>..] = [];
    for key in names { if key != "-" { comma(choices, key); } }
    var value = str(raw); to_upper(value); to_upper(choices);
    usage("mod export", str("Invalid ", option, ": '", value, "'. Choose from ", choices));
    return -1;
}

fn select_rows(t: game::Table&, r: WikiRequest&, rows: RowOptions&, build: u8[:], name_key: u8[:] = "Name", id_key: u8[:] = "Id") -> i64[>..] {
    var result: i64[>..] = [];
    let id = t.column(id_key);
    let start = if starts_with(r.filter, "^") { 1 } else { 0 };
    let suffix = ends_with(r.filter, "$") && !ends_with(r.filter, "\\$");
    let stop = if suffix { r.filter.len - 1 } else { r.filter.len };
    var error: u8[>..] = [];
    let pattern = regex::compile(r.filter[start..stop], error);
    var extended_error: u8[512] = [0; 512];
    let extended = if error.len > 0 && selection::supports_lookahead(r.filter) { selection::compile(r.filter, extended_error[..]) } else { 0 };
    defer selection::close(extended);
    if error.len > 0 && extended == 0 { usage(str(r.topic, " export"), str("argument --filter-id: invalid regular expression: ", error)); }
    fn matches_id(row: i64) -> bool {
        if r.filter.len == 0 { return true; }
        let key = field_text(t, row, id);
        if extended != 0 {
            let result = selection::match_start(extended, key, extended_error[..]);
            if result < 0 {
                var end = 0;
                while end < extended_error.len && extended_error[end] != 0 { end++; }
                fail(str("--filter-id: regular expression matching failed: ", extended_error[..end]));
            }
            return result == 1;
        }
        let a, b = regex::find(pattern, key);
        return a == 0 && (!suffix || b == key.len);
    }
    let terms = if r.ids.len > 0 { r.ids } else { r.names };
    if terms.len > 0 {
        let col = t.column(if r.ids.len > 0 { id_key } else { name_key });
        var missing: u8[>..] = [];
        for term in terms {
            let before = result.len;
            var found = false;
            for row in t.count {
                if field_text(t, row, col) == term {
                    found = true;
                    if matches_id(row) { result.push(row); }
                    if r.ids.len > 0 { break; }
                }
            }
            // The PoE 2 CLI treats each requested passive as a separate export:
            // a filtered-out operand may not silently turn it into a partial one.
            if !found || (r.topic == "passive" && r.game_id == 2 && before == result.len) {
                comma(missing, str("'", term, "'"));
            }
        }
        if missing.len > 0 && result.len > 0 { fail(str("No match for ", missing, ". Refusing a partial export.")); }
        return result;
    }
    let first = r.game_id == 1;
    let domain = mod_choice(game::mod_domains(first, build), rows.domain, "--domain");
    let generation = mod_choice(game::mod_generations(first), rows.generation, "--generation-type");
    let mode = max(0, mod_choice(["all", "normal", "ruthless"], rows.mode, "--game-mode") - 1);
    let d = t.column("Domain"); let g = t.column("GenerationType"); let m = t.column("GameMode");
    let last = if rows.stop == 0 { t.count } else { min(rows.stop, t.count) };
    for row in rows.start..last {
        if domain + generation + mode > 0 && !game::mod_matches(linked(t, row, d), linked(t, row, g), linked(t, row, m), domain, generation, mode) { continue; }
        if !matches_id(row) { continue; }
        result.push(row);
    }
    return result;
}

struct Infobox { lua: bool, width: i64, escape: bool, body: u8[>..] }
fn box(template: u8[:], width: i64, lua: bool, escape: bool = true) -> Infobox {
    return Infobox { lua, width, escape, if lua { str("return {\n") } else { str("{{", template) } };
}
fn put(b: Infobox&, key: u8[:], value: u8[:]) {
    if b.lua { lua_field(b.body, key, value); return; }
    format(b.body, "\n|", key);
    for j in max(0, b.width - key.len) { b.body.push(' '); }
    b.body.append(" = ");
    if b.escape { game::wiki_argument(b.body, value); } else { b.body.append(value); }
}
fn put(b: Infobox&, key: u8[:], value: i64) { b.put(key, str(value)); }
fn add_issue(issues: u8[>..]&, reason: u8[:]) {
    if reason.len == 0 { return; }
    if issues.len > 0 { issues.append(". "); }
    issues.append(reason);
}

fn has_issue(issues: u8[>..]&, reason: u8[:]) -> bool {
    var start = 0;
    while start <= issues.len {
        let offset = find(issues[start..], ". ");
        let stop = if offset < 0 { issues.len } else { start + offset };
        if stop - start == reason.len {
            var same = true;
            for c, i in reason { if issues[start + i] != c { same = false; break; } }
            if same { return true; }
        }
        if offset < 0 { break; }
        start = stop + 2;
    }
    return false;
}

fn finish(b: Infobox&, out: Drafts&, prefix: u8[:], id: u8[:], hold: u8[:] = "", unused: bool = false) {
    b.close_box();
    let suffix = if unused { " - unused" } else { "" };
    let label = str(prefix, "_", filename(id), suffix, if b.lua { ".lua" } else { ".txt" });
    page_review(out, label, b.body, hold, str(prefix, "_", id, suffix, ".txt"));
}

fn close_box(b: Infobox&) {
    b.body.append(if b.lua { "}" } else { "\n}}" });
}

// Batch and wiki consumers select by DAT row, not by a possibly duplicated name.
fn draft_worker(root: u8[:], patch: u8[:], language: u8[:], table: u8[:], kind: u8[:]) {
    let mods = table == "Mods.datc64";
    if !mods && table != "PassiveSkills.datc64" && table != "AlternatePassiveSkills.datc64" { fail("Invalid draft table."); }
    if kind != "lua" && kind != "template" { fail("Invalid draft format."); }
    var none: const u8[:][>..] = [];
    var r = WikiRequest { if mods { "mod" } else { "passive" }, 2, none[..], none[..], none[..], none[..], "", false };
    var rows = RowOptions { alternate: starts_with(table, "Alternate") };
    var out = Drafts { [], [] };
    let build = table_build(root, patch); let lang = language_name(language);
    if mods { mod_export(root, build, lang, r, rows, kind == "lua", out, true); }
    else { passive_export(root, build, lang, r, rows, kind == "lua", out, true); }
}

fn draft_record(row: i64, id: u8[:], text: u8[:], reason: u8[:], unused: bool = false, placeholder: bool = false, ranges: const Inactive[:] = []) {
    var line = str("[", row, ",");
    json::format_string(line, id); line.push(',');
    json::format_string(line, text); line.push(',');
    json::format_string(line, reason);
    format(line, ",", if unused { "true" } else { "false" }, ",", if placeholder { "true" } else { "false" }, ",[");
    for slot, i in ranges {
        if i > 0 { line.push(','); }
        format(line, "[", slot.index, ",", slot.low, ",", slot.high, "]");
    }
    line.append("]]\n");
    write_stdout(line);
}
