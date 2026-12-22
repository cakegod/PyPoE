import std;
import os;
import json;
import dictionary;

// Rules refer to static build metadata. Source tables and their columns borrow
// the JSON document for the duration of one generation.
struct SchemaAlias { table: const u8[:], name: const u8[:], expr: const u8[:], deps: const u8[:] }
struct SchemaSource { name: const u8[:], columns: json::Node& }
root struct SchemaRules {
    names:   u8[>..]                              = [],
    kinds:   dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    enums:   dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    first:   dictionary<const u8[:], i64>         = dictionary<const u8[:], i64> {},
    aliases: SchemaAlias[>..]                     = [],
    tables:  dictionary<const u8[:], bool>        = dictionary<const u8[:], bool> {},
}

fn schema_rules(r: SchemaRules&, id: i64) {
    for line in split(embed_file("../.cache/goose/schema-rules.tsv"), '\n') {
        if line.len < 3 || (line[0] != '0' && line[0] != '0' + id) { continue; }
        let table, rest, ok = split_once(line[2..], '\t');
        let name, params, has = split_once(rest, '\t');
        if table == "type" { r.kinds.insert(name, params); continue; }
        let expr, deps, more = split_once(params, '\t');
        if table == "enum" { r.enums.insert(retain(r.names, str(name, "\t", expr)), deps); continue; }
        if !r.first.contains(table) { r.first.insert(table, r.aliases.len); }
        r.aliases.push(SchemaAlias { table, name, expr, deps });
    }
}

fn schema_null(n: json::Node?) -> bool {
    guard n else { return true; }
    return match n.val { Null => true, _ => false };
}

fn schema_text(row: json::Node&, key: u8[:], label: u8[:], required: bool = false) -> const u8[:] {
    let member = json::member(row, key);
    if !required && schema_null(member) { return ""; }
    let text, ok = json::as_string(member);
    if !ok || (required && text.len == 0) { fail(str(label, ": invalid ", key)); }
    return text;
}

fn schema_flag(row: json::Node&, key: u8[:], label: u8[:]) -> bool {
    let value, ok = json::as_bool(json::member(row, key));
    if !ok { fail(str(label, ": invalid ", key)); }
    return value;
}

fn schema_array(row: json::Node&, key: u8[:], label: u8[:]) -> json::Node& {
    let node = json::member(row, key);
    guard node else { fail(str(label, ": missing ", key)); return row; }
    if !json_array(node) { fail(str(label, ": invalid ", key)); }
    return node;
}

struct ImportColumn {
    name:     const u8[:], kind: const u8[:], prefix: const u8[:],
    interval: bool, unique: bool,
    target:   const u8[:], key_id: const u8[:], extension: const u8[:], description: const u8[:],
}
root struct ImportedTable {
    data:    u8[>..]                      = [],
    owners:  dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    columns: ImportColumn[>..]            = [],
    fields:  PhysicalField[>..]           = [],
}

fn import_column(t: ImportedTable&, r: SchemaRules&, table: u8[:], node: json::Node&) {
    let label = str(table, " column ", t.columns.len + 1);
    let name = schema_text(node, "name", label);
    let kind = schema_text(node, "type", label, true);
    let array = schema_flag(node, "array", label);
    let interval = schema_flag(node, "interval", label);
    let unique = schema_flag(node, "unique", label);
    let description = schema_text(node, "description", label);
    let file = schema_text(node, "file", label);
    let files = json::member(node, "files");
    var extensions: u8[>..] = [];
    if files && !schema_null(files) {
        if !json_array(files) { fail(str(label, ": invalid files")); }
        json::each(files) { entry =>
            let text, valid = json::as_string(entry);
            if !valid { fail(str(label, ": invalid files")); }
            if extensions.len > 0 { extensions.append(", "); }
            extensions.append(text);
        };
    }
    let ext = if file.len > 0 { file } else { retain(t.data, extensions) };
    let references = json::member(node, "references");
    var target: const u8[:] = t.data[..0];
    var key_id: const u8[:] = name[..0];
    if references && !schema_null(references) {
        let context = str(label, " references");
        let ref = schema_text(references, "table", context, true);
        let id = schema_text(references, "column", context);
        if kind != "enumrow" {
            target = retain(t.data, str(ref, ".dat"));
            key_id = id;
            if !r.tables.contains(target) { fail(str(table, ": missing referenced table ", target)); }
        }
    }
    let prefix = if kind == "bool" { "Flag" } else if kind == "foreignrow" { if array { "Keys" } else { "Key" } } else if array { "Data" } else { "Unknown" };
    let encoding = r.kinds.get(kind);
    if kind != "array" && !encoding { fail(str(label, ": unknown column type ", gem_repr(kind))); }
    let physical = if kind == "array" { "ref|list|byte" } else if encoding { retain(t.data, str(if array { "ref|list|" } else { "" }, encoding)) } else { "" };
    t.columns.push(ImportColumn { name, physical, prefix, interval, unique, target, key_id, ext, description });
}

struct PhysicalField {
    name: const u8[:], kind: const u8[:], options: const u8[:], special: const u8[:], arg: const u8[:],
}

fn physical_field(t: ImportedTable&, rules: SchemaRules&, table: u8[:], col: ImportColumn&, name: u8[:]) {
    var options: u8[>..] = [];
    fn option(label: u8[:], value: u8[:]) {
        if options.len > 0 { options.append(", "); }
        format(options, "'", label, "': ", value);
    }
    let enumeration = rules.enums.get(str(table, "\t", name));
    if col.target.len > 0 { option("key", gem_repr(col.target)); }
    if col.key_id.len > 0 { option("key_id", gem_repr(col.key_id)); }
    if enumeration { option("enum", gem_repr(enumeration)); }
    if col.unique { option("unique", "True"); }
    if col.extension.len > 0 { option("file_path", "True"); option("file_ext", gem_repr(col.extension)); }
    if col.description.len > 0 { option("description", gem_repr(col.description)); }
    var special: const u8[:] = "";
    var arg:     const u8[:] = col.target[..0];
    if col.key_id.len == 0 && !enumeration && col.description.len == 0 {
        if col.target.len > 0 && col.extension.len == 0 {
            if col.kind == "ref|out" { special = if col.unique { "unique_ref" } else { "ref" }; }
            if col.kind == "ref|list|ref|out" && !col.unique { special = "refs"; }
            arg = col.target[..col.target.len - 4];
        } else if col.kind == "ref|string" && col.target.len == 0 && col.extension.len > 0 && !col.unique {
            special = "file"; arg = col.extension;
        }
    }
    t.fields.push(PhysicalField { name, col.kind, retain(t.data, options), special, arg });
}

// Reserve all authored names, including both endpoints of interval columns,
// before assigning any anonymous slots. This keeps physical row order intact.
fn resolve_columns(t: ImportedTable&, rules: SchemaRules&, table: u8[:]) {
    fn endpoints(name: u8[:], interval: bool) -> const u8[:], const u8[:] {
        if !interval { return name, ""; }
        let base = if ends_with(name, "Value") { name[..name.len - 5] } else { name };
        return retain(t.data, str(base, "Min")), retain(t.data, str(base, "Max"));
    }
    for &col, i in t.columns {
        if col.name.len == 0 { continue; }
        let lo, hi = endpoints(col.name, col.interval);
        for name in [lo, hi] {
            if name.len == 0 { continue; }
            let previous = t.owners.get(name);
            if previous { fail(str(table, ": columns ", previous, " and ", i + 1, " both define ", gem_repr(name), ".")); }
            t.owners.insert(name, i + 1);
        }
    }
    var counters = dictionary<const u8[:], i64> {};
    for &col, i in t.columns {
        if col.name.len > 0 {
            let lo, hi = endpoints(col.name, col.interval);
            t.physical_field(rules, table, col, lo);
            if hi.len > 0 { t.physical_field(rules, table, col, hi); }
            continue;
        }
        while true {
            var n = 0;
            counters.update(col.prefix, 0) { n = it; it++; };
            let key = retain(t.data, str(col.prefix, n));
            let lo, hi = endpoints(key, col.interval);
            if t.owners.contains(lo) || (hi.len > 0 && t.owners.contains(hi)) { continue; }
            t.owners.insert(lo, i + 1);
            t.physical_field(rules, table, col, lo);
            if hi.len > 0 {
                t.owners.insert(hi, i + 1);
                t.physical_field(rules, table, col, hi);
            }
            break;
        }
    }
}

fn numbered_group(out: u8[>..]&, group: PhysicalField[:]) -> bool {
    if group.len < 4 { return false; }
    let name = group[0].name;
    var at = name.len;
    while at > 0 && digit(name[at - 1]) { at--; }
    if at == name.len { return false; }
    let prefix = name[..at];
    let start, ok = parse_int(name[at..]);
    if !ok || start > 0x7fffffffffffffff - group.len { return false; }
    for &entry, i in group { if entry.name != str(prefix, start + i) { return false; } }
    format(out, "numbered(", gem_repr(group[0].kind), ", ", gem_repr(prefix), ", ", group.len);
    if start != 0 { format(out, ", start=", start); }
    out.push(')');
    return true;
}

fn write_group(out: u8[>..]&, group: PhysicalField[:]) {
    let first = group[0];
    if first.kind == "ref|string" && group.len == 1 {
        if first.name == "Id" && first.options == "'unique': True" { out.append("UNIQUE_ID"); return; }
        if first.options.len == 0 && first.name == "Id" { out.append("ID"); return; }
        if first.options.len == 0 && first.name == "Name" { out.append("NAME"); return; }
    }
    if first.options.len == 0 && numbered_group(out, group) { return; }
    let shortcut = first.special.len > 0;
    if first.special == "file" { format(out, "file(", gem_repr(first.arg)); }
    else if shortcut { format(out, "(", gem_repr(first.special), ", ", gem_repr(first.arg)); }
    else { format(out, "(", gem_repr(first.kind)); }
    if !shortcut || first.special == "file" || group.len != 1 || first.name != first.arg {
        for &entry in group { format(out, ", ", gem_repr(entry.name)); }
    }
    if !shortcut && first.options.len > 0 { format(out, ", {", first.options, "}"); }
    out.push(')');
}

fn write_aliases(out: u8[>..]&, t: ImportedTable&, rules: SchemaRules&, table: u8[:]) {
    let first = rules.first.get(table);
    guard first else { return; }
    var end = first + 0;
    while end < rules.aliases.len && rules.aliases[end].table == table { end++; }
    let candidates = rules.aliases[first..end];
    var expressions: const u8[:][>..] = [];
    var available = dictionary<const u8[:], bool> {};
    for &entry in candidates {
        if t.owners.contains(entry.name) { expressions.push(""); continue; }
        if entry.expr != "-" { expressions.push(entry.expr); continue; }
        var matched: const u8[:] = entry.deps[..0];
        for name in split(entry.deps, '\t') {
            if !t.owners.contains(name) { continue; }
            if matched.len > 0 { matched = entry.deps[..0]; break; }
            matched = name;
        }
        if matched.len > 0 { expressions.push(retain(t.data, str("Alias(", gem_repr(entry.name), ", ", gem_repr(matched), ")"))); }
        else { expressions.push(""); }
    }
    var changed = true;
    while changed {
        changed = false;
        for &entry, i in candidates {
            if expressions[i].len == 0 || available.contains(entry.name) { continue; }
            if entry.expr == "-" || (all(split(entry.deps, '\t')) { name => t.owners.contains(name) || available.contains(name) }) {
                available.insert(entry.name, true); changed = true;
            }
        }
    }
    var written = false;
    for &entry, i in candidates {
        if !available.contains(entry.name) { continue; }
        if !written {
            if t.fields.len > 0 { out.append(", "); }
            out.append("virtual_fields=("); written = true;
        } else { out.push(' '); }
        out.append(expressions[i]); out.push(',');
    }
    if written { out.push(')'); }
}

fn write_layout(out: u8[>..]&, rules: SchemaRules&, source: SchemaSource&) {
    var table = ImportedTable {};
    json::each(source.columns) { node => table.import_column(rules, source.name, node); };
    table.resolve_columns(rules, source.name);
    format(out, "    ", gem_repr(source.name), ": table(");
    var at = 0;
    while at < table.fields.len {
        var next = at + 1;
        while next < table.fields.len && table.fields[at].kind == table.fields[next].kind && table.fields[at].options == table.fields[next].options { next++; }
        if at > 0 { out.append(", "); }
        out.write_group(table.fields[at..next]);
        at = next;
    }
    out.write_aliases(table, rules, source.name);
    out.append("),\n");
}

fn import_schema(id: i64, document: u8[:]) -> u8[>..] {
    var nodes: json::Node[>..] = [];
    var data:  u8[>..]         = [];
    let root, error = json::parse(document, nodes, data);
    guard root else { fail(str("Invalid schema: ", error)); return str(""); }
    for &node in nodes {
        if !json_object(node) { continue; }
        var keys = dictionary<const u8[:], bool> {};
        json::each(node) { item =>
            if keys.contains(item.key) { fail(str("Duplicate schema key: ", item.key)); }
            keys.insert(item.key, true);
        };
    }
    let tables .= schema_array(root, "tables", "schema");
    var rules = SchemaRules {};
    rules.schema_rules(id);
    var sources: SchemaSource[>..] = [];
    json::each(tables) { row =>
        let name = schema_text(row, "name", "table", true);
        let mask, ok = json::as_i64(json::member(row, "validFor"));
        if !ok || mask < 1 || mask > 3 { fail(str(name, ": invalid validFor game mask.")); }
        let columns .= schema_array(row, "columns", name);
        if (mask & id) != 0 {
            let key = retain(rules.names, str(name, ".dat"));
            if rules.tables.contains(key) { fail(str(key, ": duplicate table definition for game ", id, ".")); }
            rules.tables.insert(key, true);
            sources.push(SchemaSource { key, columns });
        }
    };
    sort(sources) { a, b => compare(a.name, b.name) < 0 };
    var body = str("specification = Specification(", id, ", {\n");
    for &source in sources { body.write_layout(rules, source); }
    body.append("})");
    var out = str("\"\"\"Generated from poe-tool-dev/dat-schema.\"\"\"\n\nfrom pypoe.game.schemas.fields import ");
    var any_name = false;
    fn identifier(c: u8) -> bool { return c == '_' || digit(c) || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z'); }
    for name in ["Alias", "Specification", "TableSpec", "ColumnLayout", "ID", "NAME", "UNIQUE_ID", "VirtualField", "Zip", "file", "numbered", "table"] {
        var at = 0;
        while at < body.len {
            let pos = find(body[at..], name);
            if pos < 0 { break; }
            let start = at + pos;
            at = start + name.len;
            if (start > 0 && identifier(body[start - 1])) || (at < body.len && identifier(body[at])) { continue; }
            if any_name { out.append(", "); }
            out.append(name); any_name = true; break;
        }
    }
    out.append("\n\n");
    out.append(body);
    return out;
}

fn schema_generate(game_id: i64, source: u8[:], target: u8[:]) {
    let input = local_path(source);
    if target != "-" {
        if is_dir(target) { fail(str("Expected an output file, found a directory: ", target)); }
        if destination_state(terminated(target), terminated(input)) == 2 { fail("Choose an output file separate from the schema source."); }
    }
    var bytes: u8[>..] = [];
    if !read_file(input, bytes) { fail(str("Cannot read ", input)); }
    let text = import_schema(game_id, bytes);
    if target != "-" { check_output(target); }
    publish([0], target, false, true) { row, label, draft => draft.append(text); };
}
