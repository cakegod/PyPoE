import quantifiers;
import modifiers;
import records;
import settings;
import maps;
import modules;
import stat_lines;
import equipment;
import table_parquet;
import table_json;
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
import tables;
import pinned;
import wiki;
import gem_report;
import gem_baseline;
import gem_changes;
import gem_check;
import gem_export;
import areas;
import masteries;
import gems from "./gems";

extern fn cleanup_tables();

fn fail(message: u8[:]) {
    cleanup_tables();
    write_stderr(str("Error: ", message, "\n"));
    exit(1);
}

fn usage(route: u8[:], message: u8[:]) {
    write_stderr(str("pypoe ", route, ": ", message, if ends_with(message, " ") { "" } else { "\n" }, "Try: pypoe ", route, " --help\n"));
    exit(2);
}

fn main() {
    let argv = args();
    var map_opts = MapOptions {};
    var rows = RowOptions {};
    var opts = TableOptions { 2, false, false, false, false, false, false };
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
    var audit = GemCheckOptions {};
    var gem_id:        const u8[:] = "";
    var effect:        const u8[:] = "";
    var gem_selection: const u8[:] = "";
    var select_flag:   const u8[:] = "";
    var source_option: const u8[:] = "";
    var used = dictionary<const u8[:], bool> {};
    fn single(label: const u8[:], route: u8[:]) {
        if used.contains(label) { usage(route, str("argument ", label, ": can only be supplied once")); }
        used.insert(label, true);
    }
    var custom = false;
    var output = false;
    var exporting = false;
    var wiki:      const u8[:]      = "";
    var ids:       const u8[:][>..] = [];
    var classes:   const u8[:][>..] = [];
    var class_ids: const u8[:][>..] = [];
    var filter:    const u8[:]      = "";
    var route:     const u8[:]      = "unique find";
    var flags = true;
    var debug = false;
    var i = 1;
    while i < argv.len {
        let arg = argv[i];
        i++;
        if flags && arg == "--" { flags = false; continue; }
        if !flags || !starts_with(arg, "-") || arg == "-" {
            if route == "gem check" { usage(route, str("unrecognized arguments: ", arg)); }
            if operands.len == 1 && operands[0] == "gem" && arg == "check" { route = "gem check"; }
            if operands.len == 0 && arg == "config" { route = "config"; }
            if operands.len == 0 && arg == "table" { route = "table find"; }
            if operands.len == 1 && arg == "export" && route != "config" {
                exporting = true;
                if operands[0] == "map" { opts.game_id = 1; wiki = "map"; }
                if operands[0] == "area" { opts.game_id = 2; wiki = "area"; }
                if operands[0] == "mastery" { opts.game_id = 1; wiki = "mastery"; }
                if operands[0] == "mod" || operands[0] == "ascendancy" || operands[0] == "module" || operands[0] == "item" || operands[0] == "gem" { wiki = operands[0]; }
                route = if wiki == "mod" { "mod export" } else if wiki == "map" { "map export" } else if wiki == "area" { "area export" } else if wiki == "mastery" { "mastery export" } else if wiki == "module" { "module export" } else if wiki == "item" { "item export" } else if wiki == "ascendancy" { "ascendancy export" } else if wiki == "gem" { "gem export" } else if route == "table find" { "table export" } else { "unique export" };
            }
            if exporting && wiki == "gem" && operands.len >= 2 {
                if gem_selection == "id" { usage("gem export", "argument NAME: not allowed with argument --id"); }
                if gem_selection == "all" { usage("gem export", "argument NAME: not allowed with argument --all"); }
                if gem_selection == "name" {
                    write_stderr(str("pypoe gem export: unrecognized arguments: ", arg, "\nQuote a name or search phrase as one argument. Try: pypoe gem export --help\n"));
                    exit(2);
                }
                gem_selection = "name";
            }
            if operands.len == 0 && (arg == "item" || arg == "gem" || arg == "start" || arg == "area" || arg == "mastery") { route = arg; }
            operands.push(arg);
            continue;
        }
        if arg == "--help" || arg == "-h" {
            if route == "gem check" { write_stdout(embed_file("help/gem_check.txt")); return; }
            if operands.len > 0 && operands[0] == "mod" {
                if exporting { write_stdout(embed_file("help/mod_export.txt")); } else { write_stdout(embed_file("help/mod.txt")); }
            } else if route == "config" {
                let action = if operands.len > 1 { operands[1] } else { "" };
                if action == "get" { write_stdout(embed_file("help/config_get.txt")); }
                else if action == "set" { write_stdout(embed_file("help/config_set.txt")); }
                else if action == "unset" { write_stdout(embed_file("help/config_unset.txt")); }
                else if action == "show" { write_stdout(embed_file("help/config_show.txt")); }
                else { write_stdout(embed_file("help/config.txt")); }
            } else if operands.len > 0 && operands[0] == "start" { write_stdout(embed_file("help/start.txt")); }
            else if wiki.len > 0 {
                if wiki == "gem" { write_stdout(embed_file("help/gem_export.txt")); return; }
                if wiki == "area" { write_stdout(embed_file("help/area_export.txt")); return; }
                if wiki == "mastery" { write_stdout(embed_file("help/mastery_export.txt")); return; }
                let selection = if wiki == "map" { "(NAME ... | --all | --kind series | --kind atlas) [--series NAME | --series-id ID] [--images-dir DIR]" } else if wiki == "module" { "(tags | gemtags | ot | monster | minimap | bestiary) [--game {1,2}]" } else if wiki == "item" { "(NAME ... | --id ID | --all | --class NAME | --class-id ID) [--images-dir DIR] [--filter-name REGEX] [--game {1,2}] [--format {wikitext,lua}]" } else { "(NAME ... | --id ID | --all) [--format {wikitext,lua}]" };
                write_stdout(str("Usage: pypoe ", route, " ", selection, "\n  [--data-dir DIR] [--patch BUILD] [--language NAME] [-o FILE | --output-dir DIR] [--quiet]\n"));
            }
            else if route == "area" { write_stdout(embed_file("help/area.txt")); }
            else if route == "mastery" { write_stdout(embed_file("help/mastery.txt")); }
            else if route == "item" { write_stdout(embed_file("help/item_find.txt")); }
            else if route == "gem" {
                if operands.len > 1 && operands[1] == "find" { write_stdout(embed_file("help/gem_find.txt")); }
                else { write_stdout(embed_file("help/gem.txt")); }
            }
            else if route == "table find" { write_stdout(embed_file("help/table_find.txt")); }
            else if route == "table export" { write_stdout(embed_file("help/table_export.txt")); }
            else if exporting { write_stdout(embed_file("help/unique_export.txt")); }
            else if operands.len > 1 && operands[1] == "find" { write_stdout(embed_file("help/unique_find.txt")); }
            else { write_stdout(embed_file("help/unique.txt")); }
            return;
        }
        if arg == "--offline" { continue; }
        if arg == "--debug" { debug = true; continue; }
        if arg == "--quiet" { quiet = true; continue; }
        if route == "gem check" && arg == "--fail-on-change" { audit.fail_change = true; continue; }
        if exporting && arg == "--all" {
            if wiki == "module" { usage(route, "unrecognized arguments: --all"); }
            if wiki == "gem" {
                if gem_selection == "name" { usage("gem export", "argument --all: not allowed with argument NAME"); }
                if gem_selection == "id" { usage("gem export", "argument --all: not allowed with argument --id"); }
                gem_selection = "all";
            } else if wiki.len > 0 && wiki != "map" {
                if select_flag.len > 0 && select_flag != "--all" {
                    usage(route, str("argument --all: not allowed with argument ", select_flag));
                }
                select_flag = "--all";
            }
            every = true; continue;
        }
        if route == "table export" {
            if arg == "--compact" { opts.compact = true; continue; }
            if arg == "--objects" { opts.objects = true; continue; }
            if arg == "--ascii" { opts.ascii_only = true; continue; }
            if arg == "--virtual-fields" { opts.virtual = true; continue; }
            if arg == "--record-length" { opts.lengths = true; continue; }
        }
        let option, inline_value, eq = split_once(arg, '=');
        let short = starts_with(arg, "-o");
        let dest = short || option == "--output" || option == "--output-dir";
        let format_option = exporting && option == "--format" && wiki != "gem";
        let image_option = (wiki == "map" || wiki == "item" || wiki == "mastery") && (option == "--images-dir" || option == "--image-format");
        let map_option = wiki == "map" && (option == "--images-dir" || option == "--image-format" || option == "--kind" || option == "--series" || option == "--series-id");
        if wiki == "map" && option == "--all-series" { usage(route, "Use --kind series to list map series"); }
        let rows_option = (wiki == "mod" || wiki == "area" || wiki == "mastery") && option == "--rows";
        if rows_option {
            if eq || i + 1 >= argv.len { usage(route, "argument --rows: expected 2 arguments"); }
            if select_flag.len > 0 && select_flag != "--rows" {
                usage(route, str("argument --rows: not allowed with argument ", select_flag));
            }
            let raw_start = argv[i]; let raw_stop = argv[i + 1]; i += 2;
            let start, a = parse_int(raw_start); let stop, b = parse_int(raw_stop);
            if !a { usage(route, str("argument --rows: invalid int value: '", raw_start, "'")); }
            if !b { usage(route, str("argument --rows: invalid int value: '", raw_stop, "'")); }
            if start < 0 || start >= stop { usage(route, "--rows needs 0 <= START < STOP"); }
            if rows.start != 0 || rows.stop != 0 { usage(route, "argument --rows: can only be supplied once"); }
            rows.start = start; rows.stop = stop; select_flag = "--rows"; continue;
        }
        let row_option = (wiki == "mod" && (option == "--domain" || option == "--generation-type" || option == "--game-mode" || option == "--filter-id"))
            || ((wiki == "area" || wiki == "mastery") && option == "--filter-id");
        let id_option = (wiki == "mod" || wiki == "ascendancy" || wiki == "item" || wiki == "area" || wiki == "mastery") && option == "--id";
        let gem_option = wiki == "gem" && (option == "--id" || option == "--effect");
        let wiki_option = row_option || id_option || gem_option || map_option || (wiki == "item" && (option == "--class" || option == "--class-id" || option == "--filter-name"));
        let audit_option = route == "gem check" && (short || option == "--output" || option == "--format" || option == "--baseline");
        let table_option = (wiki.len > 0 || starts_with(route, "table ")) && option == "--patch";
        let game_option = (wiki == "item" || wiki == "mod" || wiki == "area" || wiki == "module" || starts_with(route, "table ")) && option == "--game";
        let local = (wiki.len > 0 || route == "gem check" || route == "table export" || route == "start" || route == "item" || route == "gem")
            && (option == "--data-dir" || option == "--language" || option == "--patch")
            && !((wiki == "map" || wiki == "mastery" || route == "gem check") && option == "--language");
        if (starts_with(route, "table ") || route == "gem check") && option == "--unique-snapshot" { usage(route, str("unrecognized arguments: ", arg)); }
        if !audit_option && !wiki_option && !local && !table_option && !game_option && !image_option && option != "--unique-snapshot" && option != "--config" && !(exporting && (dest || format_option)) {
            usage(route, str("unrecognized arguments: ", arg));
        }
        var value: const u8[:] = inline_value;
        if short && arg.len > 2 && !eq { value = arg[2..]; }
        else if !eq {
            if i == argv.len || (argv[i].len > 1 && starts_with(argv[i], "-")) { usage(route, str("argument ", option, ": expected one argument")); }
            value = argv[i]; i++;
        }
        if image_option && wiki != "map" {
            if trim(value).len == 0 { usage(route, str("argument ", option, ": expected a non-blank value")); }
            single(option, route);
            if option == "--images-dir" { map_opts.images = value; }
            else if value != "dds" { usage(route, "Only DDS output is supported."); }
            continue;
        }
        if map_option {
            if trim(value).len == 0 { usage(route, "Expected nonblank option; use --kind series to list series"); }
            if option == "--kind" {
                if value != "item" && value != "atlas" && value != "series" { usage(route, "Expected item, atlas or series"); }
                map_opts.kind = value;
            } else if option == "--images-dir" { map_opts.images = value; }
            else if option == "--image-format" { if value != "dds" { usage(route, "Only DDS output is supported."); } }
            else {
                if map_opts.series.len > 0 { usage(route, "Select once with --series or --series-id"); }
                map_opts.series = value; map_opts.by_id = option == "--series-id";
            }
            continue;
        }
        if trim(value).len == 0 {
            if route == "table export" && option == "--language" { fail("Invalid language ''."); }
            if option == "--filter-id" && (wiki == "mod" || wiki == "area" || wiki == "mastery") {
                usage(route, "argument --filter-id: give a pattern, or use --all to select every row");
            }
            usage(route, str("argument ", if short || option == "--output" { "-o/--output" } else { option }, ": expected a non-blank value"));
        }
        // Offline unique commands intentionally don't load game configuration.
        if option == "--config" { profile = value; continue; }
        if audit_option && (option == "--baseline" || option == "--format") {
            single(option, route);
            if option == "--baseline" { audit.baseline = value; }
            else {
                if value != "json" && value != "summary" { usage(route, str("argument --format: invalid choice: '", value, "' (choose from 'summary', 'json')")); }
                audit.json = value == "json";
            }
            continue;
        }
        if gem_option {
            single(option, route);
            if option == "--id" {
                if gem_selection == "name" { usage("gem export", "argument --id: not allowed with argument NAME"); }
                if gem_selection == "all" { usage("gem export", "argument --id: not allowed with argument --all"); }
                gem_id = value; gem_selection = "id";
            } else { effect = value; }
            continue;
        }
        if wiki_option {
            if option == "--id" {
                if select_flag.len > 0 && select_flag != "--id" {
                    usage(route, str("argument --id: not allowed with argument ", select_flag));
                }
                select_flag = "--id";
                ids.push(value);
            }
            else if option == "--domain" { single(option, route); rows.domain = value; }
            else if option == "--generation-type" { single(option, route); rows.generation = value; }
            else if option == "--game-mode" { single(option, route); rows.mode = value; }
            else if option == "--class" { classes.push(value); }
            else if option == "--class-id" { class_ids.push(value); }
            else { single(option, route); filter = value; }
            continue;
        }
        if game_option {
            if value != "1" && value != "2" { usage(route, "Expected --game 1 or 2"); }
            opts.game_id = if value == "1" { 1 } else { 2 };
            continue;
        }
        if local || table_option {
            single(option, route);
            if option == "--data-dir" { folder_opt = value; }
            else if option == "--language" {
                if wiki.len > 0 && wiki != "map" && wiki != "mastery" && !valid_language(value) {
                    usage(route, str("argument --language: Invalid language '", value, "'. Choose from ", preferences()[0].choices, "."));
                }
                language_opt = value;
            }
            else {
                if !build_number(value) {
                    usage(route, str("argument --patch: Invalid patch version '", value, "'; expected dotted numbers"));
                }
                patch_opt = value;
            }
            if (wiki == "map" || wiki == "mastery") && (option == "--data-dir" || option == "--patch") {
                if source_option.len > 0 && source_option != option {
                    usage(route, str("argument ", option, ": not allowed with argument ", source_option));
                }
                source_option = option;
            }
            continue;
        }
        if option == "--unique-snapshot" {
            if custom { usage(route, "argument --unique-snapshot: can only be supplied once"); }
            custom = true; raw_path = value;
        } else if option == "--format" {
            if route == "table export" {
                if value != "json" && value != "parquet" { usage(route, "Expected --format json or parquet"); }
                opts.parquet = value == "parquet";
                continue;
            }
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
    if route == "config" { config_command(operands[1..], profile); return; }
    if exporting && language_opt.len > 0 && opts.game_id == 1
        && (wiki == "mod" || wiki == "item" || wiki == "area" || wiki == "ascendancy" || wiki == "module") {
        usage(route, str("--language for ", route, " is PoE 2 only. For PoE 1 use --config FILE."));
    }
    let source = Selection { folder_opt, language_opt, patch_opt, profile, debug };
    if route == "gem check" { gem_check(source, audit, local_path(raw_target), quiet); return; }
    if wiki == "gem" {
        if gem_selection.len == 0 {
            write_stderr("pypoe gem export: one of the arguments NAME --id --all is required\nExample: pypoe gem export -o ice.wiki \"Ice Nova\"\n");
            exit(2);
        }
        if every && (!folder || effect.len > 0) { usage("gem export", "Use --all with --output-dir DIR and no --effect."); }
        if !every && folder { usage("gem export", "--output-dir requires --all. For one gem, use -o FILE."); }
        let gem_target = local_path(raw_target);
        if !every && gem_target != "-" && is_dir(gem_target) {
            fail(str("Expected an output file, found a directory: ", gem_target));
        }
        var query: const u8[:] = "";
        if gem_selection == "id" {
            if !starts_with(gem_id, "Metadata/") || trim(gem_id["Metadata/".len..]).len == 0 {
                usage("gem export", "--id needs the exact Metadata/... identifier.");
            }
            query = gem_id;
        } else if gem_selection == "name" {
            let name = operands[2];
            if trim(name).len == 0 || starts_with(folded(name), "metadata/") {
                usage("gem export", "Give one gem name or use --id Metadata/… for an exact game ID.");
            }
            query = name;
        }
        gem_export(source, query, effect, gem_target, quiet);
        return;
    }
    if operands.len == 1 && route == "area" { write_stdout(embed_file("help/area.txt")); return; }
    if operands.len == 1 && route == "mastery" { write_stdout(embed_file("help/mastery.txt")); return; }
    if operands.len == 1 && route == "gem" { write_stdout(embed_file("help/gem.txt")); return; }
    if wiki.len > 0 {
        let request = WikiRequest { wiki, opts.game_id, operands[2..], ids[..], classes[..], class_ids[..], filter, every };
        wiki_export(source, request, local_path(raw_target), folder, quiet, lua, map_opts, rows);
        return;
    }
    if starts_with(route, "table ") {
        if operands.len < 2 || (operands[1] != "find" && operands[1] != "export") { usage(route, "Expected find or export"); }
        if exporting { export_tables(source, opts, operands[2..], every, local_path(raw_target), folder, quiet); }
        else { find_tables(opts, patch_opt, operands[2..]); }
        return;
    }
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
        let saving = folder || target != "-";
        if saving && destination_state(terminated(target), terminated(path)) == 2 {
            fail("Choose an output file separate from the unique snapshot.");
        }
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
        if saving { check_output(target); }
        save(chosen, target, folder, lua, quiet);
        return;
    }
    if records.len == 0 { fail("No unique item names available."); }
    let query = if operands.len == 3 { operands[2] } else { "" };
    let hits = search(choices, records.len, query);
    for hit in hits { print(choices[hit.index].name); }
}
