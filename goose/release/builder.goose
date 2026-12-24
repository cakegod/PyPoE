namespace release;
import std;
import os;
import dictionary;
import json;
import storage from "../storage";
import game from "../game";
import formats from "../formats";

const BUILDER_PAGE_BYTES:    i64         = 192 * 1024;
const UNKNOWN_LAYOUT_REASON: const u8[:] = "_UnknownLayoutError: ";

struct TableFile {
    key:    const u8[:] = "",
    path:   const u8[:] = "",
    known:  bool        = false,
    header: i64         = -1,
}

struct BuildInput {
    root:     const u8[:] = "",
    output:   const u8[:] = "",
    build:    const u8[:] = "",
    game_id:  i64         = 2,
    language: const u8[:] = "English",
    indexed:  bool        = true,
}

struct JsonObj {
    count:  i64     = 0,
    indent: i64     = 4,
    text:   u8[>..] = [],
}

fn validate_input(input: BuildInput&) -> u8[>..] {
    if input.game_id != 2 || input.build.len == 0 || !valid_patch(input.build) || input.language != "English" {
        return str("A pinned English PoE 2 client is required for catalog data");
    }
    if !input.indexed {
        return str("An indexed PoE 2 client is required for table discovery");
    }
    return str("");
}

fn catalog_is_fresh(cat: Catalog&) -> bool {
    return cat.store.len == 0 && cat.directory.len == 0 && cat.build.len == 0
        && cat.layout_digest.len == 0 && cat.expected.len == 0 && !cat.has_expected
        && cat.shards.len == 0 && cat.outcomes.len == 0 && cat.unindexed.len == 0;
}

fn table_name(key: u8[:]) -> const u8[:] {
    if ends_with(key, ".dat") { return key[..key.len - 4]; }
    return key;
}

fn arena_text(arena: u8[>..]&, text: u8[:]) -> const u8[:] {
    let start = arena.len;
    arena.append(text);
    return arena[start..];
}

fn lowercase_arena(arena: u8[>..]&, text: u8[:]) -> const u8[:] {
    let start = arena.len;
    for c in text {
        arena.push(if c == '\\' { '/' } else if c >= 'A' && c <= 'Z' { c + 32 } else { c });
    }
    return arena[start..];
}

fn discover_tables<Exists>(specs: const game::TableSpec[:], directories: const u8[:][:], arena: u8[>..]&, out: TableFile[>..]&) {
    out.clear();
    var keys:    const u8[:][>..] = [];
    var lowers:  const u8[:][>..] = [];
    var headers: i64[>..]         = [];
    var index = dictionary<const u8[:], i64> {};
    for spec in specs {
        if !ends_with(spec.name, ".dat") { continue; }
        let key = arena_text(arena, spec.name);
        let lower = lowercase_arena(arena, key);
        let at = index.get(lower);
        if at {
            keys[at] = key; headers[at] = spec.header;
        } else {
            index.insert(lower, keys.len);
            keys.push(key);
            lowers.push(lower);
            headers.push(spec.header);
        }
    }
    for pass in 2 {
        let wanted: const u8[:] = if pass == 0 { "data/balance/" } else { "data/" };
        for path in directories {
            let folded = lowercase_arena(arena, path);
            var slash: i64 = -1;
            for c, i in folded { if c == '/' { slash = i; } }
            if slash < 0 || folded[..slash + 1] != wanted { continue; }
            let base = path[slash + 1..];
            if !(ends_with(base, ".dat") || ends_with(base, ".datc64") || ends_with(base, ".dat64")) { continue; }
            let key_owned = formats::table_key(path);
            let key = arena_text(arena, key_owned[..]);
            let lower = lowercase_arena(arena, key);
            if index.get(lower) { continue; }
            index.insert(lower, keys.len);
            keys.push(key);
            lowers.push(lower);
            headers.push(-1);
        }
    }
    var order: i64[>..] = [];
    for i in keys.len { order.push(i); }
    sort(order) { a, b => compare(lowers[a], lowers[b]) < 0 };
    for idx in order {
        let key = keys[idx];
        var candidates: const u8[:][>..] = [];
        formats::table_candidates(key, 2, "English", 1, arena, candidates);
        var present = false;
        for path in candidates {
            if Exists(path) {
                let owned = str(path);
                out.push(TableFile { key, arena_text(arena, owned[..]), headers[idx] >= 0, headers[idx] });
                present = true;
                break;
            }
        }
        if !present { out.push(TableFile { key, "", headers[idx] >= 0, headers[idx] }); }
    }
}

// ---------------------------------------------------------------------------
// Small deterministic JSON writer for tables.json (indent=2, ensure_ascii=False).
// ---------------------------------------------------------------------------

fn json_spaces(out: u8[>..]&, n: i64) {
    for i in n { out.push(' '); }
}

fn json_string(out: u8[>..]&, text: u8[:]) {
    let hex = "0123456789abcdef";
    out.push('"');
    for c in text {
        if c == '"' { out.append("\\\""); }
        else if c == '\\' { out.append("\\\\"); }
        else if c == 8 { out.append("\\b"); }
        else if c == 12 { out.append("\\f"); }
        else if c == 10 { out.append("\\n"); }
        else if c == 13 { out.append("\\r"); }
        else if c == 9 { out.append("\\t"); }
        else if c < 32 {
            out.append("\\u00");
            out.push(hex[c / 16]);
            out.push(hex[c % 16]);
        } else {
            out.push(c);
        }
    }
    out.push('"');
}

fn json_prop(obj: JsonObj&, key: u8[:]) {
    if obj.count > 0 { obj.text.push(','); }
    obj.text.push('\n');
    json_spaces(obj.text, obj.indent);
    json_string(obj.text, key);
    obj.text.append(": ");
    obj.count++;
}

fn json_prop_string(obj: JsonObj&, key: u8[:], value: u8[:]) {
    json_prop(obj, key);
    json_string(obj.text, value);
}

fn json_prop_int(obj: JsonObj&, key: u8[:], value: i64) {
    json_prop(obj, key);
    append_i64(obj.text, value);
}

fn json_string_array(out: u8[>..]&, values: const u8[:][:], indent: i64) {
    if values.len == 0 { out.append("[]"); return; }
    out.push('[');
    for value, i in values {
        if i > 0 { out.push(','); }
        out.push('\n');
        json_spaces(out, indent + 2);
        json_string(out, value);
    }
    out.push('\n');
    json_spaces(out, indent);
    out.push(']');
}

fn json_prop_strings(obj: JsonObj&, key: u8[:], values: const u8[:][:]) {
    json_prop(obj, key);
    json_string_array(obj.text, values, obj.indent);
}

fn append_unindexed(obj: JsonObj&, cat: Catalog&, table: u8[:]) {
    var keys: const u8[:][>..] = [];
    for item in cat.unindexed {
        if item.table != table { continue; }
        var seen = false;
        for existing in keys { if existing == item.key { seen = true; break; } }
        if !seen { keys.push(item.key); }
    }
    if keys.len == 0 { return; }
    json_prop(obj, "unindexed");
    obj.text.push('{');
    for key, ki in keys {
        if ki > 0 { obj.text.push(','); }
        obj.text.push('\n');
        json_spaces(obj.text, obj.indent + 2);
        json_string(obj.text, key);
        obj.text.append(": [");
        var first = true;
        for item in cat.unindexed {
            if item.table != table || item.key != key { continue; }
            if !first { obj.text.push(','); }
            obj.text.push('\n');
            json_spaces(obj.text, obj.indent + 4);
            append_i64(obj.text, item.row);
            first = false;
        }
        obj.text.push('\n');
        json_spaces(obj.text, obj.indent + 2);
        obj.text.push(']');
    }
    obj.text.push('\n');
    json_spaces(obj.text, obj.indent);
    obj.text.push('}');
}

fn has_unindexed(cat: Catalog&, table: u8[:]) -> bool {
    for item in cat.unindexed { if item.table == table { return true; } }
    return false;
}

fn json_dataset(obj: JsonObj&, ds: Dataset&, cat: Catalog&) {
    json_prop_string(obj, "name", ds.name);
    json_prop_string(obj, "digest", ds.digest);
    json_prop_int(obj, "count", ds.count);
    json_prop_string(obj, "key", ds.key);
    json_prop_string(obj, "build", ds.build);
    if has_unindexed(cat, ds.name) { append_unindexed(obj, cat, ds.name); }
}

// ---------------------------------------------------------------------------
// Cell conversion. Each output cell either stores a scalar directly or uses
// the raw Lua literal form for floats, lists and integers Lua cannot hold.
// ---------------------------------------------------------------------------

fn append_i64_literal(out: u8[>..]&, value: i64) {
    if value > -9007199254740992 && value < 9007199254740992 {
        append_i64(out, value);
    } else {
        out.push('"');
        append_i64(out, value);
        out.push('"');
    }
}

fn append_u64_literal(out: u8[>..]&, value: u64) {
    if value < 9007199254740992 {
        append_u64(out, value);
    } else {
        out.push('"');
        append_u64(out, value);
        out.push('"');
    }
}

fn unsigned_cell(arena: u8[>..]&, value: u64) -> Cell {
    if value < 9007199254740992 { return uint_cell(value); }
    let start = arena.len;
    append_u64(arena, value);
    return text_cell(arena[start..]);
}

fn signed_cell(arena: u8[>..]&, value: i64) -> Cell {
    if value > -9007199254740992 && value < 9007199254740992 { return int_cell(value); }
    let start = arena.len;
    append_i64(arena, value);
    return text_cell(arena[start..]);
}

fn literal_error(table: u8[:], row: i64, column: u8[:], problem: u8[:]) -> u8[>..] {
    return str(problem, " in ", table, " row ", row, ", column ", column);
}

fn append_list_value(t: game::Table&, xs: game::Cells&, j: i64, arena: u8[>..]&, table: u8[:], row: i64, column: u8[:]) -> u8[>..] {
    if xs.kind == game::Kind.Text {
        let text, ok = t.string_at(xs.integer(j));
        if !ok { return literal_error(table, row, column, "invalid string"); }
        lua_quote(arena, text);
        return str("");
    }
    if xs.missing(j) { arena.append("nil"); return str(""); }
    if xs.kind == game::Kind.Float {
        let number, valid = xs.number(j);
        if !valid || !is_finite(number) || !lua_float_literal(arena, number) {
            return literal_error(table, row, column, "unrepresentable float");
        }
        return str("");
    }
    if xs.kind == game::Kind.Flag {
        arena.append(if xs.integer(j) != 0 { "true" } else { "false" });
        return str("");
    }
    if xs.kind == game::Kind.Unsigned || xs.kind == game::Kind.Ref {
        append_u64_literal(arena, xs.integer(j) as! u64);
        return str("");
    }
    if xs.kind == game::Kind.Signed || xs.kind == game::Kind.IntPointer {
        append_i64_literal(arena, xs.integer(j));
        return str("");
    }
    return literal_error(table, row, column, "unsupported list value");
}

fn table_cells(t: game::Table&, table: u8[:], arena: u8[>..]&, cells: Cell[>..]&) -> u8[>..] {
    for row in t.count {
        for c in t.columns {
            if c.many {
                let xs, ok = t.list(row, c);
                if !ok { return literal_error(table, row, c.name, "invalid list"); }
                let start = arena.len;
                arena.push('{');
                for j in xs.count {
                    if j > 0 { arena.push(','); }
                    let err = append_list_value(t, xs, j, arena, table, row, c.name);
                    if err.len > 0 { return err; }
                }
                arena.push('}');
                cells.push(raw_cell(arena[start..]));
                continue;
            }
            let xs = t.cells(row, c);
            if xs.count != 1 { return literal_error(table, row, c.name, "invalid cell"); }
            if xs.kind == game::Kind.Text {
                let text, ok = t.string_at(xs.integer(0));
                if !ok { return literal_error(table, row, c.name, "invalid string"); }
                cells.push(text_cell(arena_text(arena, text[..])));
                continue;
            }
            if xs.missing(0) {
                cells.push(nil_cell());
                continue;
            }
            if xs.kind == game::Kind.Float {
                let number, ok = xs.number(0);
                if !ok || !is_finite(number) {
                    return literal_error(table, row, c.name, "unrepresentable float");
                }
                let start = arena.len;
                if !lua_float_literal(arena, number) {
                    return literal_error(table, row, c.name, "unrepresentable float");
                }
                cells.push(raw_cell(arena[start..]));
            } else if xs.kind == game::Kind.Flag {
                cells.push(bool_cell(xs.integer(0) != 0));
            } else if xs.kind == game::Kind.Unsigned || xs.kind == game::Kind.Ref {
                cells.push(unsigned_cell(arena, xs.integer(0) as! u64));
            } else if xs.kind == game::Kind.Signed || xs.kind == game::Kind.IntPointer {
                cells.push(signed_cell(arena, xs.integer(0)));
            } else {
                return literal_error(table, row, c.name, "unsupported value");
            }
        }
    }
    return str("");
}

fn header_links(header: i64, fields: const u8[:][:], arena: u8[>..]&, links: ColumnLink[>..]&) -> bool {
    if header < 0 { return true; }
    let bytes = storage::headers(header);
    let text, _, found = split_once(bytes, 0);
    if !found { return false; }
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, nodes, decoded);
    guard root else { return false; }
    var valid = true; var i = 0;
    json::each(root) { column =>
        let field = string_field(column, "name");
        if i >= fields.len || field != fields[i] { valid = false; }
        let target = string_field(column, "key");
        if target.len > 0 {
            let offset, ok = json::as_i64(json::member(column, "key_offset"));
            if !ok { valid = false; }
            links.push(ColumnLink { arena_text(arena, field), arena_text(arena, table_name(target)), offset, arena_text(arena, string_field(column, "key_id")) });
        }
        i++;
    };
    return valid && i == fields.len;
}

fn add_known_table(cat: Catalog&, name: u8[:], raw: u8[:], entry: TableFile, input: BuildInput&, row: JsonObj&, ds: Dataset&) -> u8[>..] {
    let word: i64 = if formats::table_is_64bit(entry.path) { 8 } else { 4 };
    let columns = game::schema(2, input.build, name, word);
    let table = game::open_dat(raw, columns[..], word);
    if table.width == 0 { return str("ValueError: Invalid DAT layout or header"); }
    var fields: const u8[:][>..] = [];
    var types:  const u8[:][>..] = [];
    for col in table.columns {
        fields.push(col.name);
        types.push(col.encoding);
    }
    json_prop_strings(row, "fields", fields[..]);
    var key = game::schema_key(2, input.build, name);
    if key.len == 0 {
        for field in fields { if field == "Id" { key = "Id"; break; } }
    }
    var arena: u8[>..]   = [];
    var cells: Cell[>..] = [];
    let failed = table_cells(table, name, arena, cells);
    if failed.len > 0 { return str("ValueError: ", failed); }
    var links: ColumnLink[>..] = [];
    if !header_links(entry.header, fields[..], arena, links) { return str("ValueError: Catalog column metadata mismatch"); }
    let err = add_rows(cat, name, fields[..], types[..], key, cells[..], table.count, &ds, links[..]);
    if err.len > 0 { return str("ValueError: ", err); }
    return str("");
}

fn add_table_cells(cat: Catalog&, name: u8[:], fields: const u8[:][:], types: const u8[:][:], key: u8[:], cells: Cell[:], expected: i64, ds: Dataset&) -> u8[>..] {
    let err = add_rows(cat, name, fields, types, key, cells, expected, ds);
    if err.len > 0 { return str("ValueError: ", err); }
    return str("");
}

fn mat_cells(table: formats::MatTable&, arena: u8[>..]&, cells: Cell[>..]&, limit: i64 = -1) {
    let total = if limit < 0 { table.records.len } else { min(limit, table.records.len) };
    for i in total {
        let record = table.records[i];
        if record.kind == formats::MatKind.Pair {
            cells.push(uint_cell(1));
            cells.push(unsigned_cell(arena, record.key));
            cells.push(unsigned_cell(arena, record.value));
            cells.push(nil_cell());
            cells.push(nil_cell());
        } else {
            cells.push(uint_cell(2));
            cells.push(unsigned_cell(arena, record.key));
            cells.push(nil_cell());
            cells.push(unsigned_cell(arena, record.start));
            let start = arena.len;
            arena.push('{');
            for j in record.count {
                if j > 0 { arena.push(','); }
                append_u64(arena, table.words[record.first + j]);
            }
            arena.push('}');
            cells.push(raw_cell(arena[start..]));
        }
    }
}

fn add_mat_table(cat: Catalog&, name: u8[:], raw: u8[:], row: JsonObj&, ds: Dataset&) -> u8[>..] {
    json_prop_string(row, "layout", "mat_table");
    let fields: const u8[:][] = ["Section", "Key", "Unknown0", "Offset", "Words"];
    let types:  const u8[:][] = ["uint", "ulong", "ulong", "uint", "ref|list|ushort"];
    json_prop_strings(row, "fields", fields[..]);
    var parsed = formats::MatTable {};
    let ok = formats::parse_mat_table(raw, parsed);
    var arena: u8[>..]   = [];
    var cells: Cell[>..] = [];
    if !ok {
        // The parser retains valid records yielded before a late error. Feed
        // them through the catalog flush path, then discard every shard.
        mat_cells(parsed, arena, cells);
        if cells.len > 0 {
            var partial = Dataset {};
            let ignored = add_rows(cat, name, fields[..], types[..], "", cells[..], parsed.records.len + 1, &partial);
        }
        return str("ValueError: ", parsed.error);
    }
    mat_cells(parsed, arena, cells);
    return add_table_cells(cat, name, fields[..], types[..], "", cells[..], parsed.records.len, ds);
}

fn add_languages(cat: Catalog&, name: u8[:], raw: u8[:], row: JsonObj&, ds: Dataset&) -> u8[>..] {
    json_prop_string(row, "layout", "languages");
    let fields: const u8[:][] = [
        "Id", "Name", "NativeName", "Locale", "ShortCode",
        "Unknown0", "Unknown1", "Unknown2",
    ];
    let types: const u8[:][] = [
        "uint", "ref|string", "ref|string", "ref|string",
        "ref|string", "uint", "uint", "uint",
    ];
    json_prop_strings(row, "fields", fields[..]);
    var decoded: u8[>..] = [];
    let rows, ok = game::languages(raw, decoded);
    if !ok { return str("ValueError: Invalid languages.dat"); }
    var arena: u8[>..]   = [];
    var cells: Cell[>..] = [];
    for item, index in rows {
        cells.push(uint_cell(index as u64));
        for value in item.strings { cells.push(text_cell(arena_text(arena, value))); }
        for flag in item.flags { cells.push(uint_cell(flag)); }
    }
    return add_table_cells(cat, name, fields[..], types[..], "Id", cells[..], rows.len, ds);
}

fn add_empty_table(cat: Catalog&, name: u8[:], row: JsonObj&, ds: Dataset&) -> u8[>..] {
    json_prop_string(row, "layout", "empty");
    let no_fields: const u8[:][] = [];
    let no_types:  const u8[:][] = [];
    json_prop_strings(row, "fields", no_fields[..]);
    var no_cells: Cell[>..] = [];
    return add_table_cells(cat, name, no_fields[..], no_types[..], "", no_cells[..], -1, ds);
}

fn is_empty_marker(raw: u8[:]) -> bool {
    if raw.len != 12 { return false; }
    for i in 4 { if raw[i] != 0 { return false; } }
    for i in 4..12 { if raw[i] != 0xbb { return false; } }
    return true;
}

fn add_table(input: BuildInput&, cat: Catalog&, entry: TableFile, raw: u8[:], name: u8[:], row: JsonObj&, ds: Dataset&) -> u8[>..] {
    json_prop_string(row, "sha256", catalog_digest(raw)[..]);
    var failure: u8[>..] = [];
    if entry.known {
        failure = add_known_table(cat, name, raw, entry, input, row, ds);
    } else {
        let lower = ascii_lower(entry.path);
        if lower[..] == "data/balance/languages.dat" {
            failure = add_languages(cat, name, raw, row, ds);
        } else if lower[..] == "data/mat_table.dat" {
            failure = add_mat_table(cat, name, raw, row, ds);
        } else if is_empty_marker(raw) {
            failure = add_empty_table(cat, name, row, ds);
        } else {
            json_prop_int(row, "size", raw.len);
            return str(UNKNOWN_LAYOUT_REASON);
        }
    }
    if failure.len > 0 { return failure; }
    json_dataset(row, ds, cat);
    json_prop_string(row, "status", "ready");
    return str("");
}

fn rollback_shards(cat: Catalog&, before: i64) -> u8[>..] {
    while cat.shards.len > before {
        let last = cat.shards[cat.shards.len - 1];
        var digest: u8[>..] = [];
        digest.append(last.digest);
        var path: u8[>..] = [];
        path.append(last.path);
        if !delete_file(path[..]) {
            return str("OSError: Cannot remove incomplete catalog shard: ", path[..]);
        }
        remove_shard(cat, digest[..]);
    }
    return str("");
}

fn issue_name(issue: CatalogIssue) -> u8[:] {
    return match issue { Absent => "absent", Unknown => "unknown", Error => "error" };
}

fn build_catalog_with<Read>(input: BuildInput&, entries: const TableFile[:], cat: Catalog&) -> u8[>..] {
    let invalid = validate_input(input);
    if invalid.len > 0 { return invalid; }
    if !catalog_is_fresh(cat) { return str("Catalog must be empty before building"); }
    copy_text(cat.directory, str(input.output, "/data"));
    copy_text(cat.build, input.build);
    copy_text(cat.layout_digest, game::layout_digest_for(2, input.build));
    cat.page_bytes = BUILDER_PAGE_BYTES;
    cat.has_expected = entries.len > 0;
    for entry in entries { cat.expected.push(keep(cat, table_name(entry.key))); }
    var records: u8[>..] = [];
    records.push('{');
    var first_record = true;
    for entry in entries {
        let name = table_name(entry.key);
        let before = cat.shards.len;
        var row = JsonObj { indent: 4 };
        json_prop(row, "path");
        if entry.path.len > 0 { json_string(row.text, entry.path); }
        else { row.text.append("null"); }
        var failure: u8[>..] = [];
        if entry.path.len == 0 {
            let recorded = record_issue(cat, name, CatalogIssue.Absent);
            if recorded.len > 0 { return str("ValueError: ", recorded); }
            json_prop_string(&row, "status", "absent");
        } else {
            var raw: u8[>..] = [];
            if !Read(entry.path, raw, failure) {
                if failure.len == 0 { failure = str("OSError: Specified file '", entry.path, "' can not be found in the Index, content.ggpk or disk"); }
            } else {
                var ds = Dataset {};
                failure = add_table(input, cat, entry, raw[..], name, &row, ds);
            }
        }
        if failure.len > 0 {
            let rollback_error = rollback_shards(cat, before);
            if rollback_error.len > 0 { return rollback_error; }
            let issue = if starts_with(failure, UNKNOWN_LAYOUT_REASON) { CatalogIssue.Unknown } else { CatalogIssue.Error };
            let recorded = record_issue(cat, name, issue);
            if recorded.len > 0 { return str("ValueError: ", recorded); }
            json_prop_string(&row, "status", issue_name(issue));
            json_prop_string(&row, "reason", failure);
        }
        if !first_record { records.push(','); }
        first_record = false;
        records.push('\n');
        json_spaces(records, 2);
        json_string(records, name);
        records.append(": {");
        records.append(row.text);
        records.push('\n');
        json_spaces(records, 2);
        records.push('}');
    }
    if !first_record { records.push('\n'); }
    records.push('}');
    records.push('\n');
    if !write_file(str(input.output, "/tables.json"), records[..]) {
        return str("OSError: Short write for tables.json");
    }
    var none = Manifest {};
    let manifest_text = manifest(cat, &none);
    if !write_file(str(input.output, "/catalog.lua"), manifest_text[..]) {
        return str("OSError: Short write for catalog.lua");
    }
    return str("");
}
