import dictionary;
import json;
import storage from "../storage";
import game from "../game";
import std;
import binary;
import testing;

fn header_for(patch: u8[:], name: u8[:], game_id: i64 = 2) -> u8[>..] {
    for spec in game::catalog(game_id, patch) {
        if spec.name == name { return storage::headers(spec.header); }
    }
    return str("");
}

fn check_keys<T>(t: T&, patch: u8[:], name: u8[:], keys: const u8[:][:], target: u8[:], game_id: i64 = 2) {
    let raw = header_for(patch, name, game_id);
    let headers = split(raw, 0);
    t.check(headers.len >= 3);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(headers[2], nodes, decoded);
    t.check((root) != null, err);
    for key in keys {
        let field = json::member(root, key);
        if target.len == 0 { t.check((field) == null, key); continue; }
        let value, ok = json::as_string(json::member(field, "key"));
        t.check(ok, key);
        t.equal(value, target, key);
    }
}

fn field_value(table: game::Table&, name: u8[:]) -> i64 {
    let cells = table.cells(0, table.column(name));
    return cells.integer(0);
}

fn metadata_string(node: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(node, key));
    return value;
}

fn integer_key(kind: game::Kind) -> bool {
    return kind == game::Kind.Signed || kind == game::Kind.Unsigned || kind == game::Kind.Ref;
}

// Compare the ordered export metadata to the native reader, resolving named
// keys against the selected game's catalogue rather than the latest patch.
fn bundled_table<T>(t: T&, spec: game::TableSpec, game_id: i64, layouts: dictionary<const u8[:], const u8[:]>&) {
    let word = if game_id == 1 { 4 } else { 8 };
    let columns = game::layout(spec.description, word);
    t.check(columns.len > 0);
    let raw = storage::headers(spec.header);
    let headers = split(raw, 0);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let physical, error = json::parse(headers[0], nodes, decoded);
    guard physical else { t.check(false, error); return; }
    var i = 0;
    json::each(physical) { field =>
        let col = columns[i]; i++;
        t.equal(metadata_string(field, "name"), col.name);
        t.equal(metadata_string(field, "type"), col.encoding);
        let key = metadata_string(field, "key");
        let id = metadata_string(field, "key_id");
        let offset, ok = json::as_i64(json::member(field, "key_offset"));
        t.check(ok && (offset == 0 || (key.len > 0 && id.len == 0)));
        let enumeration = metadata_string(field, "enum");
        if enumeration.len > 0 {
            t.check(integer_key(col.kind));
            t.check(find(embed_file("../data/enums.tsv"), str(game_id, "\t", enumeration, "\t")) >= 0, enumeration);
        }
        if key.len == 0 { t.equal(id.len, 0); }
        else {
            t.equal(enumeration, "");
            let target = layouts.get(key);
            t.check((target) != null, key);
            if id.len == 0 { t.check(integer_key(col.kind), col.name); }
            else if target {
                let other = game::layout(target, word);
                t.check(any(other) { it.name == id && !it.many && ((integer_key(col.kind) && integer_key(it.kind)) || (col.kind == game::Kind.Text && it.kind == game::Kind.Text)) }, id);
            }
        }
    };
    t.equal(i, columns.len);
    let last = columns[i - 1];
    var row: u8[>..] = [];
    binary::write_u32le(row, 1);
    row.resize(4 + last.offset + last.size, 0);
    row.push_n(0xbb, 8);
    t.equal(game::open_dat(row, columns, word).count, 1);
    if headers[1] == "[]" { return; }
    let virtuals, err = json::parse(headers[3], nodes, decoded);
    guard virtuals else { t.check(false, err); return; }
    json::each(virtuals) { field =>
        let label = metadata_string(field, "name");
        t.check(!(any(columns) { it.name == label }), label);
        let inputs = json::member(field, "fields");
        let zip, valid = json::as_bool(json::member(field, "zip"));
        let alias, known = json::as_bool(json::member(field, "alias"));
        t.check(valid && known && !(alias && zip));
        var count = 0;
        if inputs {
            json::each(inputs) { input =>
                let name, text = json::as_string(input);
                t.check(text);
                let group = json::member(virtuals, name);
                if group {
                    t.check(!(name == label), name);
                    if zip {
                        let nested, present = json::as_bool(json::member(group, "zip"));
                        t.check(present && !nested, name);
                    }
                }
                else { t.check(any(columns) { it.name == name && (!zip || it.many) }, name); }
                count++;
            };
        }
        t.check(count > 0 && (!alias || count == 1), label);
    };
}

fn bundled_catalog<T>(t: T&, game_id: i64, patch: u8[:], count: i64) {
    let tables = game::catalog(game_id, patch);
    let reload = game::catalog(game_id, patch);
    t.equal(tables.len, count);
    t.equal(reload.len, count);
    let digest = game::layout_digest_for(game_id, patch);
    t.equal(digest.len, 64);
    let expected = if game_id == 1 { "6bb76ede5bf3daaa7bbc2fd5080ef13b7b3dff63cf751e2d395e04645c6b0a24" }
        else { "41cc6aad8fc0020738b59536bd63fe282c2cc9180570aafa98f7d2d02c53a66e" };
    t.equal(digest, expected);
    var layouts = dictionary<const u8[:], const u8[:]> {};
    for spec in tables { t.check(layouts.insert(spec.name, spec.description), spec.name); }
    for spec, i in tables {
        t.it(spec.name) {
            t.equal(reload[i].name, spec.name);
            t.equal(reload[i].header, spec.header);
            t.equal(reload[i].description, spec.description);
            bundled_table(t, spec, game_id, layouts);
        };
    }
}
