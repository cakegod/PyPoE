import json;
import dictionary;

fn field(row: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(row, key));
    return value;
}

fn validate_row(row: json::Node&, path: u8[:], number: i64) {
    let prefix = str(path, ": unique item ", number, ": ");
    for key in ["name", "base_item", "class_id", "flavour_text", "drop_info", "review_note"] {
        let node = json::member(row, key);
        let required = key == "name" || key == "base_item" || key == "class_id";
        guard node else {
            if required { fail(str(prefix, "Object missing required field `", key, "`")); }
            continue;
        }
        let value, ok = json::as_string(node);
        if !ok { fail(str(prefix, "Expected `str` - at `$.", key, "`")); }
        if required && trim(value).len == 0 { fail(str(prefix, "Expected `str` matching regex '\\\\S' - at `$.", key, "`")); }
    }
    for key in ["implicit_mods", "explicit_mods"] {
        let mods = json::member(row, key);
        if mods {
            match mods.val { Arr => {}, _ => { fail(str(prefix, "Expected array: ", key)); }, }
            json::each(mods) { mod =>
                let value, ok = json::as_string(mod);
                if !ok || trim(value).len == 0 { fail(str(prefix, "Invalid ", key)); }
            };
        }
    }
    let corrupted = json::member(row, "is_corrupted");
    if corrupted {
        let value, ok = json::as_bool(corrupted);
        if !ok { fail(str(prefix, "Expected bool: is_corrupted")); }
    }
    let limit = json::member(row, "jewel_limit");
    if limit {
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
