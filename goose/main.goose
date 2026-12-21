import std;
import os;
import json;
import dictionary;
import names;

fn fail(message: u8[:]) {
    write_stderr(str("Error: ", message, "\n"));
    exit(1);
}

import snapshot;

fn usage(route: u8[:], message: u8[:]) {
    write_stderr(str("pypoe ", route, ": ", message, if ends_with(message, " ") { "" } else { "\n" }, "Try: pypoe ", route, " --help\n"));
    exit(2);
}

fn main() {
    let argv = args();
    var path:     const u8[:]      = "pypoe/resources/poe2/poe2db_uniques.json";
    var operands: const u8[:][>..] = [];
    var flags = true;
    var i = 1;
    while i < argv.len {
        let arg = argv[i];
        i++;
        if flags && arg == "--" { flags = false; continue; }
        if flags && arg == "--offline" { continue; }
        if flags && arg == "--config" && i < argv.len { i++; continue; }
        if flags && arg == "--unique-snapshot" && i < argv.len { path = argv[i]; i++; continue; }
        if flags && starts_with(arg, "--unique-snapshot=") { path = arg[18..]; continue; }
        if flags && starts_with(arg, "-") { usage("unique find", str("unrecognized arguments: ", arg)); }
        operands.push(arg);
    }
    if operands.len < 2 || operands[0] != "unique" || operands[1] != "find" { usage("unique find", "Expected unique find"); }
    if operands.len > 3 { usage("unique find", str("unrecognized arguments: ", operands[3], "\nQuote a name or search phrase as one argument. ")); }
    var text: u8[>..] = [];
    guard read_file(path, text) else { fail(str("Unique data file not found: ", path, ". Check the path to your JSON snapshot.")); return; }
    var doc:     json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let root, err = json::parse(text, doc, decoded);
    validate_json(path, text, doc, err);
    guard root else { fail(err); return; }
    match root.val { Obj => {}, _ => { fail(str("Unique data file \"", path, "\" has no uniques list. Use a JSON object with a \"uniques\" array.")); }, }
    let rows = json::member(root, "uniques");
    guard rows else { fail(str("Invalid unique data file \"", path, "\": Object missing required field `uniques`")); return; }
    match rows.val { Arr => {}, _ => { fail(str("Invalid unique data file \"", path, "\": Expected array: uniques")); }, }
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
        match aliases.val { Obj => {}, _ => { fail(str(path, ": invalid aliases.")); }, }
        json::each(aliases) { alias =>
            let name, ok = json::as_string(alias);
            let target = lookup.get(folded(name));
            guard target else { fail(str(path, ": unknown unique alias target.")); continue; }
            if !ok || trim(alias.key).len == 0 || choices[target].name != name { fail(str(path, ": unknown unique alias target.")); }
            add(alias.key, target);
        };
    }
    if records.len == 0 { fail("No unique item names available."); }
    let query = if operands.len == 3 { operands[2] } else { "" };
    let hits = search(choices, records.len, query);
    for hit in hits { print(choices[hit.index].name); }
}
