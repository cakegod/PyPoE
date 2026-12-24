import json;
import dictionary;

fn field(row: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(row, key));
    return value;
}

fn expect(node: json::Node&, kind: u8[:], prefix: u8[:], location: u8[:]) {
    let actual = match node.val {
        Obj => "object", Arr => "array", Str => "str", Bool => "bool",
        Int => "int", Num => "float", Null => "null",
    };
    if kind != actual {
        fail(str(prefix, "Expected `", kind, "`, got `", actual, "`", location));
    }
}

fn nonblank(value: u8[:], prefix: u8[:], location: u8[:]) {
    if trim(value).len == 0 { fail(str(prefix, "Expected `str` matching regex '\\\\S' - at `", location, "`")); }
}

fn validate_metadata(root: json::Node&, prefix: u8[:]) {
    for key in ["source", "fetched_at"] {
        let node = json::member(root, key);
        if node { expect(node, "str", prefix, str(" - at `$.", key, "`")); }
    }
    let aliases = json::member(root, "aliases");
    if aliases {
        expect(aliases, "object", prefix, " - at `$.aliases`");
        json::each(aliases) { alias =>
            nonblank(alias.key, prefix, "key` in `$.aliases");
            expect(alias, "str", prefix, " - at `$.aliases[...]`");
        };
    }
}

fn validate_row(row: json::Node&, path: u8[:], number: i64) {
    let prefix = str(path, ": unique item ", number, ": ");
    expect(row, "object", prefix, "");
    for key in ["name", "base_item", "class_id", "flavour_text", "drop_info", "review_note"] {
        let node = json::member(row, key);
        let required = key == "name" || key == "base_item" || key == "class_id";
        guard node else {
            if required { fail(str(prefix, "Object missing required field `", key, "`")); }
            continue;
        }
        expect(node, "str", prefix, str(" - at `$.", key, "`"));
        if required { nonblank(field(row, key), prefix, str("$.", key)); }
    }
    for key in ["implicit_mods", "explicit_mods"] {
        let mods = json::member(row, key);
        if mods {
            expect(mods, "array", prefix, str(" - at `$.", key, "`"));
            var index = 0;
            json::each(mods) { mod =>
                let location = str("$.", key, "[", index, "]");
                expect(mod, "str", prefix, str(" - at `", location, "`"));
                let value, ok = json::as_string(mod);
                nonblank(value, prefix, location);
                index++;
            };
        }
    }
    let corrupted = json::member(row, "is_corrupted");
    if corrupted { expect(corrupted, "bool", prefix, " - at `$.is_corrupted`"); }
    let limit = json::member(row, "jewel_limit");
    if limit {
        expect(limit, "int", prefix, " - at `$.jewel_limit`");
        let n, ok = json::as_i64(limit);
        if !ok || n < 1 { fail(str(prefix, "Expected `int` >= 1 - at `$.jewel_limit`")); }
    }
}

fn validate_json(path: u8[:], text: u8[:], doc: json::Node[:], err: u8[:]) {
    let prefix = str("Invalid unique data file \"", path, "\": ");
    if err.len > 0 {
        let parts = words(err);
        let pos, ok = parse_int(parts[parts.len - 1]);
        if ok && pos >= 0 && pos <= text.len {
            var line = 1;
            var column = 1;
            var index = 0;
            each_utf8(text[..pos]) { c =>
                if c == 10 { line++; column = 1; } else { column++; }
                index++;
            };
            var what: const u8[:] = "Expecting value";
            if find(err, "expected a key") >= 0 { what = "Expecting property name enclosed in double quotes"; }
            if find(err, "expected ':'") >= 0 { what = "Expecting ':' delimiter"; }
            if find(err, "expected ','") >= 0 { what = "Expecting ',' delimiter"; }
            fail(str(prefix, what, ": line ", line, " column ", column, " (char ", index, ")"));
        }
        fail(str(prefix, err));
    }
    for &node in doc {
        match node.val {
            Obj => {
                var seen = dictionary<const u8[:], bool> {};
                json::each(node) { child =>
                    if !seen.insert(child.key, true) { fail(str(prefix, "Duplicate JSON key: '", child.key, "'")); }
                };
            },
            _ => {},
        }
    }
}

fn with_uniques<Use>(path: u8[:], custom: bool) {
    var text: u8[>..] = [];
    if !custom { text.append(embed_file("../pypoe/resources/poe2/poe2db_uniques.json")); }
    else if !read_file(path, text) { fail(str("Unique data file not found: ", path, ". Check the path to your JSON snapshot.")); return; }
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    validate_json(path, text, doc, err);
    guard root else { fail(err); return; }
    match root.val { Obj => {}, _ => { fail(str("Unique data file \"", path, "\" has no uniques list. Use a JSON object with a \"uniques\" array.")); }, }
    let rows = json::member(root, "uniques");
    guard rows else { fail(str("Invalid unique data file \"", path, "\": Object missing required field `uniques`")); return; }
    let prefix = str("Invalid unique data file \"", path, "\": ");
    expect(rows, "array", prefix, " - at `$.uniques`");
    validate_metadata(root, prefix);
    var keys:    u8[>..]          = [];
    var choices: Choice[>..]      = [];
    var records: json::Node&[>..] = [];
    var lookup = dictionary<const u8[:], i64> {};
    fn add(name: const u8[:], target: i64) {
        let from = keys.len;
        keys.append(folded(name));
        let key = keys[from..];
        if !lookup.insert(key, target) { fail(str(path, ": duplicate unique name or alias.")); }
        choices.push(Choice { name: name, target: target, key: key });
    }
    json::each(rows) { row =>
        validate_row(row, path, records.len + 1);
        add(field(row, "name"), records.len);
        records.push(row);
    };
    let aliases = json::member(root, "aliases");
    if aliases {
        json::each(aliases) { alias =>
            let name, ok = json::as_string(alias);
            let target = lookup.get(folded(name));
            guard target else { fail(str(path, ": unknown unique alias target.")); continue; }
            if !ok || trim(alias.key).len == 0 || choices[target].name != name { fail(str(path, ": unknown unique alias target.")); }
            add(alias.key, target);
        };
    }
    Use(root, records, choices, lookup);
}
