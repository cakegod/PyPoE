import std;
import dictionary;
import json;

struct Rows { first: bool, count: i64, body: u8[>..] }
fn rows(first: bool) -> Rows { return Rows { first, 0, str("local data = {") }; }
fn begin_row(r: Rows&) {
    if r.count > 0 { r.body.append(",\n"); }
    else if !r.first { r.body.push('\n'); }
    r.body.append("\t{\n"); r.count++;
}
fn end_row(r: Rows&) { r.body.append("\t}"); }
fn raw_field(r: Rows&, key: u8[:], value: u8[:]) {
    format(r.body, "\t\t", key, " = ", value, if r.first { ", \n" } else { ",\n" });
}
fn string_field(r: Rows&, key: u8[:], value: u8[:]) {
    if !r.first { raw_field(r, key, lua_quote(value)); return; }
    var s: u8[>..] = []; json::format_string(s, value); raw_field(r, key, s);
}
fn finish_rows(r: Rows&, out: Drafts&, name: u8[:]) {
    if !r.first && r.count > 0 { r.body.push('\n'); }
    r.body.append("}\nreturn data");
    page(out, str(if r.first { "" } else { "lua_module_" }, name, ".lua"), r.body);
}
fn decimal_field(r: Rows&, key: u8[:], value: f64) {
    var b: u8[64] = [0; 64]; let n = decimal(value, b);
    if n == 0 { fail("Invalid module number."); }
    if contains(b[..n], '.') || contains(b[..n], 'e') { raw_field(r, key, b[..n]); }
    else { raw_field(r, key, str(b[..n], ".0")); }
}
fn module_links(text: u8[:], strip: bool) -> u8[>..] {
    var out: u8[>..] = []; var rest: const u8[:] = text;
    while rest.len > 0 {
        let pre, tail, found = split_once(rest, '['); out.append(pre); if !found { break; }
        let token, end, closed = split_once(tail, ']');
        if !closed { out.push('['); out.append(tail); break; }
        let id, label, both = split_once(token, '|');
        if strip { out.append(if both { label } else { id }); }
        else { format(out, "{{keyword|", token, "}}"); }
        rest = end;
    }
    return out;
}
fn module_text(root: u8[:], path: u8[:], index: storage::Index&) -> u8[>..] {
    var raw: u8[>..] = [];
    if !storage::load(root, path, index, raw) { fail(str("Cannot read ", path)); }
    let text, ok = game::stat_text(raw); if !ok { fail(str("Invalid text: ", path)); }
    return text;
}
fn object_stats(root: u8[:], first: bool, lang: u8[:], out: Drafts&) {
    let csd = if first { "Metadata/StatDescriptions/stat_descriptions.csd" } else { "Data/StatDescriptions/stat_descriptions.csd" };
    let paths: const u8[:][] = ["Metadata/Characters/Character.ot", "Metadata/Monsters/Monster.ot", csd];
    var index = storage::Index {}; if !storage::index_data(root, paths[..], index) { fail("Cannot read object index."); }
    let text = module_text(root, csd, index);
    var blocks = dictionary<const u8[:], const u8[:]> {};
    var start = -1; var pos = 0;
    for line in split(text, '\n') {
        if trim(line) == "description" { start = pos; }
        else if start >= 0 && trim(line).len > 0 {
            let keys = words(line);
            if keys.len == 2 && keys[0] == "1" && !blocks.contains(keys[1]) { blocks.insert(keys[1], text[start..]); }
            start = -1;
        }
        pos += line.len + 1;
    }
    for name, i in ["Character", "Monster"] {
        let file = module_text(root, paths[i], index);
        var r = rows(first); var active = false;
        for raw in split(file, '\n') {
            let line = trim(raw);
            if line == "Stats" { active = true; continue; }
            if !active { continue; } if line == "}" { break; }
            let key, rhs, found = split_once(line, '='); if !found { continue; }
            let n, valid = parse_int(trim(rhs)); if !valid || n == 0 { continue; }
            let id = trim(key);
            begin_row(r); string_field(r, "name", name); string_field(r, "id", id); raw_field(r, "value", str(n));
            var label: u8[>..] = [];
            let entry = blocks.get(id);
            if entry { let rendered, ok = game::translate(entry, id, [n], lang); if ok { label.append(module_links(rendered, true)); } }
            string_field(r, "stat_text", label); end_row(r);
        }
        finish_rows(r, out, str(if first { name } else if i == 0 { "character" } else { "monster" }, "_stats"));
    }
}
