import game from "./game";
import storage from "./storage";
import discovery;
import profile;
import std;
import os;
import json;
import dictionary;
import names;
import drafts;
import snapshot;
import guide;

fn fail(message: u8[:]) {
    write_stderr(str("Error: ", message, "\n"));
    exit(1);
}

fn usage(route: u8[:], message: u8[:]) {
    write_stderr(str("pypoe ", route, ": ", message, if ends_with(message, " ") { "" } else { "\n" }, "Try: pypoe ", route, " --help\n"));
    exit(2);
}

fn main() {
    let argv = args();
    var profile:      const u8[:]      = "";
    var folder_opt:   const u8[:]      = "";
    var patch_opt:    const u8[:]      = "";
    var language_opt: const u8[:]      = "";
    var raw_path:     const u8[:]      = "pypoe/resources/poe2/poe2db_uniques.json";
    var operands:     const u8[:][>..] = [];
    var raw_target:   const u8[:]      = "-";
    var folder = false;
    var lua = false;
    var quiet = false;
    var every = false;
    var custom = false;
    var output = false;
    var exporting = false;
    var route: const u8[:] = "unique find";
    var flags = true;
    var i = 1;
    while i < argv.len {
        let arg = argv[i];
        i++;
        if flags && arg == "--" { flags = false; continue; }
        if !flags || !starts_with(arg, "-") || arg == "-" {
            if operands.len == 1 && arg == "export" { exporting = true; route = "unique export"; }
            if operands.len == 0 && (arg == "item" || arg == "gem" || arg == "start") { route = arg; }
            operands.push(arg);
            continue;
        }
        if arg == "--help" || arg == "-h" {
            if operands.len > 0 && operands[0] == "start" { write_stdout(embed_file("help/start.txt")); }
            else if route == "item" { write_stdout(embed_file("help/item_find.txt")); }
            else if route == "gem" { write_stdout(embed_file("help/gem_find.txt")); }
            else if exporting { write_stdout(embed_file("help/unique_export.txt")); }
            else if operands.len > 1 && operands[1] == "find" { write_stdout(embed_file("help/unique_find.txt")); }
            else { write_stdout(embed_file("help/unique.txt")); }
            return;
        }
        if arg == "--offline" { continue; }
        if arg == "--quiet" { quiet = true; continue; }
        if exporting && arg == "--all" { every = true; continue; }
        let option, inline_value, eq = split_once(arg, '=');
        let short = starts_with(arg, "-o");
        let dest = short || option == "--output" || option == "--output-dir";
        let local = (route == "start" || route == "item" || route == "gem") && (option == "--data-dir" || option == "--language" || option == "--patch");
        if !local && option != "--unique-snapshot" && option != "--config" && !(exporting && (dest || option == "--format")) {
            usage(route, str("unrecognized arguments: ", arg));
        }
        var value: const u8[:] = inline_value;
        if short && arg.len > 2 && !eq { value = arg[2..]; }
        else if !eq {
            if i == argv.len || (argv[i].len > 1 && starts_with(argv[i], "-")) { usage(route, str("argument ", option, ": expected one argument")); }
            value = argv[i]; i++;
        }
        if trim(value).len == 0 {
            usage(route, str("argument ", if short || option == "--output" { "-o/--output" } else { option }, ": expected a non-blank value"));
        }
        // Offline unique commands intentionally don't load game configuration.
        if option == "--config" { profile = value; continue; }
        if local {
            if option == "--data-dir" { folder_opt = value; }
            else if option == "--language" { language_opt = value; }
            else { patch_opt = value; }
            continue;
        }
        if option == "--unique-snapshot" {
            if custom { usage(route, "argument --unique-snapshot: can only be supplied once"); }
            custom = true; raw_path = value;
        } else if option == "--format" {
            if value != "wikitext" && value != "lua" { usage(route, str("argument --format: invalid choice: '", value, "' (choose from 'wikitext', 'lua')")); }
            lua = value == "lua";
        } else {
            let directory = option == "--output-dir";
            if output {
                let label = if directory { "--output-dir" } else { "-o/--output" };
                if folder == directory { usage(route, str("argument ", label, ": can only be supplied once")); }
                usage(route, str("argument ", label, ": not allowed with argument ", if folder { "--output-dir" } else { "-o/--output" }));
            }
            output = true; folder = directory; raw_target = value;
        }
    }
    let source = Selection { folder_opt, language_opt, patch_opt, profile };
    if route == "item" || route == "gem" {
        if operands.len < 2 || operands[1] != "find" || operands.len > 3 { usage(route, "Expected find [TEXT]"); }
        let query = if operands.len == 3 { operands[2] } else { "" };
        discover(source, route, query, false);
        return;
    }
    let path = local_path(raw_path);
    let target = local_path(raw_target);
    let starting = operands.len > 0 && operands[0] == "start";
    if starting && operands.len > 3 { usage("start", "Too many arguments"); }
    if !starting && (operands.len < 2 || operands[0] != "unique" || (!exporting && operands[1] != "find")) { usage(route, "Expected unique find or export"); }
    if exporting {
        if every == (operands.len > 2) { usage(route, "Give one or more unique names, or use --all"); }
        for name in operands[2..] { if trim(name).len == 0 { usage(route, "argument NAME: expected a non-blank value"); } }
        if folder || target != "-" { check_output(target, path); }
    } else if operands.len > 3 { usage(route, str("unrecognized arguments: ", operands[3], "\nQuote a name or search phrase as one argument. ")); }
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
    if starting { guide(choices, records, operands[1..], source); return; }
    if exporting {
        var selected: bool[>..] = [];
        for i in records.len { selected.push(every); }
        for name in operands[2..] {
            let id = lookup.get(folded(name));
            guard id else {
                fail(str("No matching export for '", name, "'.", suggestion(choices, name), "\nFind names with pypoe unique find TEXT."));
                return;
            }
            selected[id] = true;
        }
        var chosen: json::Node&[>..] = [];
        for row, index in records { if selected[index] { chosen.push(row); } }
        if chosen.len == 0 {
            write_stderr(str("Warning: No unique items found in ", path, "\n"));
            fail("No matching export. Check the in-game or snapshot spelling and your filters.");
        }
        save(chosen, target, folder, lua, quiet);
        return;
    }
    if records.len == 0 { fail("No unique item names available."); }
    let query = if operands.len == 3 { operands[2] } else { "" };
    let hits = search(choices, records.len, query);
    for hit in hits { print(choices[hit.index].name); }
}
