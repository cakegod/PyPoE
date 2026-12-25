import knowledge from "./knowledge";
import profiling from "./profiling";
import commands;
import cache_verify;
import download;
import workspace;
import schema_import;
import quantifiers;
import modifiers.exporter;
import modifiers.worker;
import replay;
import records;
import batch;
import skill1;
import skill1_projector;
import monsters.exporter;
import monsters.worker;
import incursion.incursion;
import settings;
import maps.exporter;
import modules;
import stat_lines;
import equipment;
import .tables.table_parquet;
import .tables.table_json;
import .tables.table_window;
import game from "./game";
import formats from "./formats";
import storage from "./storage";
import release from "./release";
import source from "./source";
import discovery;
import profile;
import std;
import os;
import json;
import dictionary;
import names;
import drafts;
import snapshot;
import browser.browser;
import guide;
import .tables.tables;
import pinned;
import wiki;
import gem_cli;
import gem_inspect;
import gem_report;
import gem_baseline;
import gem_changes;
import gem_check;
import gem_export;
import areas.exporter;
import passives.masteries;
import passives.passives;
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

struct ParsedCommand {
    program:       const u8[:],
    operands:      const u8[:][:],
    ids:           const u8[:][:],
    quiet:         bool,
    publish:       bool,
    english_links: bool,
    data_dir:      const u8[:],
    output:        const u8[:],
    state:         const u8[:],
    cache:         const u8[:],
    gem:           GemArguments,
    topic:         const u8[:],
    game_id:       i64,
    rows:          RowOptions,
    every:         bool,
    patch:         const u8[:],
}

fn main() {
    let input = args();
    if input.len >= 2 && input[1] == "knowledge" { knowledge::command(input[2..]); return; }
    if input.len >= 2 && input[1] == "research" { knowledge::reason_command(input[1..]); return; }
    if input.len >= 2 && (input[1] == "replay-mod" || input[1] == "replay-passive") { replay_draft(input); return; }
    if input.len == 5 && input[1] == "catalog-worker" { let selected = Selection { input[2], "English", input[3], "", false }; catalog_tables(selected, true, input[4], true); return; }
    if input.len >= 6 && input[1] == "mod-rows-worker" { mod_rows_worker(input[2], input[3], input[4], input[5], input[6..]); return; }
    if input.len >= 7 && input[1] == "monster-rows-worker" { monster_rows_worker(input[2], input[3], input[4], input[5], input[6], input[7..]); return; }
    if input.len == 7 && input[1] == "draft-worker" { draft_worker(input[2], input[3], input[4], input[5], input[6]); return; }
    if input.len == 6 && input[1] == "bundle-worker" { artwork_download(input[2], input[3], input[4], input[5]); return; }
    if input.len == 3 && input[1] == "web-worker" { workspace(input[2]); return; }
    if input.len == 1 && browser_desktop() != 0 { browser_command(input[1..]); return; }
    if input.len > 1 && input[1] == "web" { browser_command(input[2..]); return; }
    run_cli(input) { request => true };
}

// Parse and validate before touching the selected data source or starting
// any command. Callers may inspect the request without dispatching it.
fn run_cli<Dispatch>(input) {
    var argv: const u8[:][>..] = [];
    for token in input { argv.push(token); }
    var english_links = true;
    var state: const u8[:] = argv[0][..0];
    var latest = false;
    var force = false;
    var fail_fast = false;
    var title_snapshot: const u8[:] = argv[0][..0];
    var topic_gem = false;
    var command = command_info("pypoe");
    var help = false;
    var offline = false;
    var resolved_build: u8[>..] = [];
    var cache = CacheRequest {};
    var live = false;
    var upstream = false;
    var allow_download = false;
    var approved:      const u8[:] = argv[0][..0];
    var wiki_snapshot: const u8[:] = argv[0][..0];
    var map_opts = MapOptions {};
    var rows = RowOptions {};
    var id_filter: const u8[:] = argv[0][..0];
    var opts = TableOptions { 2, false, false, false, false, false, false };
    var profile:         const u8[:]      = argv[0][..0];
    var folder_opt:      const u8[:]      = argv[0][..0];
    var patch_opt:       const u8[:]      = argv[0][..0];
    var language_opt:    const u8[:]      = argv[0][..0];
    var raw_path:        const u8[:]      = argv[0][..0];
    var operands:        const u8[:][>..] = [];
    var destination_arg: const u8[:]      = argv[0][..0];
    var folder = false;
    var lua = false;
    var quiet = false;
    var every = false;
    var audit = GemCheckOptions {};
    var gem = GemArguments {};
    var select_flag:   const u8[:] = "";
    var source_option: const u8[:] = argv[0][..0];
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
    var filter:    const u8[:]      = argv[0][..0];
    var route:     const u8[:]      = "unique find";
    var flags = true;
    var debug = false;
    var i = 1;
    while i < argv.len {
        let arg = argv[i];
        i++;
        if flags && (arg == "--help" || arg == "-h") { write_stdout(command.text); return; }
        if help {
            if starts_with(arg, "-") { unknown_option(command, arg); }
            command = subcommand(command, arg);
            continue;
        }
        if flags && operands.len == 0 {
            if arg == "help" { help = true; continue; }
            if arg == "--version" || arg == "-V" {
                write_stdout(str("PyPoE ", embed_file("data/pypoe-version"), "\n")); return;
            }
            if arg == "--completion" || starts_with(arg, "--completion=") {
                var shell: const u8[:] = arg[..0];
                if arg != "--completion" { shell = arg["--completion=".len..]; }
                else if i < argv.len { shell = argv[i]; i++; }
                if !command_word("bash zsh fish powershell", shell) { command_error(command, "Choose bash, zsh, fish or powershell."); }
                write_stdout(command_info(shell).text); return;
            }
        }
        if flags && arg == "--" { flags = false; continue; }
        if !flags || !starts_with(arg, "-") || arg == "-" {
            if command.children.len > 0 { command = subcommand(command, arg); }
            if route == "gem check" { usage(route, str("unrecognized arguments: ", arg)); }
            if operands.len == 1 && operands[0] == "gem" && arg == "check" { route = "gem check"; }
            if operands.len == 1 && operands[0] == "gem" && arg == "inspect" { route = "gem inspect"; }
            if operands.len == 0 && arg == "config" { route = "config"; }
            if operands.len == 0 && arg == "table" { route = "table find"; }
            if command.program == "pypoe table catalog" { route = "table catalog"; }
            if operands.len == 1 && arg == "export" && route != "config" {
                exporting = true;
                if operands[0] == "map" { opts.game_id = 1; wiki = "map"; }
                if operands[0] == "area" || operands[0] == "monster" { opts.game_id = 2; wiki = if operands[0] == "area" { "area" } else { "monster" }; }
                if operands[0] == "mastery" { opts.game_id = 1; wiki = "mastery"; }
                if operands[0] == "passive" || operands[0] == "mod" || operands[0] == "ascendancy" || operands[0] == "module" || operands[0] == "item" || operands[0] == "gem" { wiki = command.program[6..command.program.len - 7]; }
                route = if wiki.len > 0 { command.program[6..] } else if route == "table find" { "table export" } else { "unique export" };
            }
            if command.program == "pypoe tui" { route = "tui"; }
            if operands.len == 1 && (operands[0] == "tui" || operands[0] == "build" || operands[0] == "schema" || operands[0] == "wiki" || operands[0] == "batch" || operands[0] == "site" || operands[0] == "skill" || command.program == "pypoe gem package") {
                route = command.program[6..];
            }
            if (wiki == "gem" || route == "gem inspect" || route == "gem package") && operands.len >= 2 {
                gem.choose_gem(route, GemSelector.Name { arg });
            }
            if operands.len == 0 && (arg == "item" || arg == "gem" || arg == "start" || arg == "area" || arg == "mastery") { route = command.program[6..]; }
            operands.push(arg);
            continue;
        }
        if arg == "--offline" { single("--offline", route); offline = true; continue; }
        if arg == "--debug" { single("--debug", route); debug = true; continue; }
        if arg == "--quiet" || arg == "-q" { single("-q/--quiet", route); quiet = true; continue; }
        if starts_with(arg, "-q") {
            single("-q/--quiet", route); quiet = true;
            if arg[2] != 'o' { unknown_option(command, str("-", arg[2..])); }
        }
        if route == "gem check" && arg == "--fail-on-change" { audit.fail_change = true; continue; }
        if wiki == "passive" && arg == "--alternate" { single(arg, route); rows.alternate = true; continue; }
        if exporting && arg == "--all" {
            if wiki == "module" { usage(route, "unrecognized arguments: --all"); }
            if wiki == "gem" {
                gem.choose_gem(route, GemSelector.All);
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
        let short = starts_with(arg, "-o") || starts_with(arg, "-qo");
        if wiki == "map" && option == "--all-series" { usage(route, "Use --kind series to list map series"); }
        let guide_option = route == "start" && (option == "--language" || option == "--unique-snapshot");
        if !short && !guide_option && !command_word(command.options, option) { unknown_option(command, arg); }
        if option == "--no-english-file-links" { single(option, route); english_links = false; continue; }
        if option == "--latest" || option == "--force" {
            single(option, route);
            if eq { usage(route, str("argument ", option, ": ignored explicit argument")); }
            if option == "--latest" { latest = true; } else { force = true; }
            continue;
        }
        if option == "--live" { single(option, route); live = true; continue; }
        let remote = starts_with(route, "wiki ") || route == "site export";
        let rule = if remote { command.option_rule(option) } else { OptionRule { false, "", "", "" } };
        if remote && rule.kind == "flag" && option != "--allow-download" {
            single(option, route);
            if eq { usage(route, str("argument ", option, ": ignored explicit argument")); }
            if option == "--all" { every = true; }
            continue;
        }
        if route == "batch export" && option == "--fail-fast" {
            single(option, route); if eq { usage(route, "argument --fail-fast: ignored explicit argument"); } fail_fast = true; continue;
        }
        if option == "--upstream" { upstream = true; continue; }
        if option == "--allow-download" { allow_download = true; continue; }
        let dest = short || option == "--output" || option == "--output-dir";
        let format_option = exporting && option == "--format" && wiki != "gem";
        let image_option = (wiki == "map" || wiki == "item" || wiki == "mastery" || wiki == "module" || wiki == "passive") && (option == "--images-dir" || option == "--image-format");
        let map_option = wiki == "map" && (option == "--kind" || option == "--series" || option == "--series-id");
        let rows_option = (wiki == "mod" || wiki == "monster" || wiki == "area" || wiki == "passive" || wiki == "mastery") && option == "--rows";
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
            || ((wiki == "monster" || wiki == "area" || wiki == "passive" || wiki == "mastery") && option == "--filter-id");
        let id_option = (wiki == "mod" || wiki == "ascendancy" || wiki == "item" || wiki == "monster" || wiki == "area" || wiki == "passive" || wiki == "mastery") && option == "--id";
        let inspect = route == "gem inspect";
        let package = route == "gem package";
        let build_action = route == "build verify" || route == "build download";
        let schema = route == "schema generate";
        let batch = route == "batch export";
        let gem_option = ((wiki == "gem" || package) && (option == "--id" || option == "--effect"))
            || (inspect && (option == "--id" || option == "--article" || option == "--base-revision"));
        let wiki_option = row_option || id_option || gem_option || map_option || (wiki == "item" && (option == "--class" || option == "--class-id" || option == "--filter-name"));
        let audit_option = ((inspect || route == "gem check") && (short || option == "--output"))
            || (route == "gem check" && (option == "--format" || option == "--baseline"));
        let table_option = (wiki.len > 0 || starts_with(route, "table ")) && option == "--patch";
        let game_option = (route == "tui table" || build_action || schema || batch || wiki == "passive" || wiki == "item" || wiki == "mod" || wiki == "monster" || wiki == "area" || wiki == "module" || starts_with(route, "table ")) && option == "--game";
        let local = (route == "tui table" || batch || package || wiki.len > 0 || inspect || route == "gem check" || route == "table export" || route == "table catalog" || route == "start" || route == "item" || route == "gem")
            && (option == "--data-dir" || option == "--language" || option == "--patch")
            && !((wiki == "map" || wiki == "mastery" || route == "gem check") && option == "--language");
        if (starts_with(route, "table ") || inspect || route == "gem check") && option == "--unique-snapshot" { usage(route, str("unrecognized arguments: ", arg)); }
        let extra = (batch && option == "--wiki-titles") || (remote && rule.found) || (build_action && (option == "--cache-dir" || option == "--table" || option == "--patch"))
            || (schema && (short || option == "--output"))
            || (package && option == "--output-dir")
            || (route == "wiki publish" && option == "--sha256")
            || (route == "wiki compare" && (option == "--page" || option == "--state-dir" || option == "--wiki-snapshot"))
            || (route == "skill export" && option == "--gem")
            || (route == "table catalog" && option == "--output-dir")
            || (wiki == "item" && option == "--filter-id");
        if !extra && !audit_option && !wiki_option && !local && !table_option && !game_option && !image_option && option != "--unique-snapshot" && option != "--config" && !(exporting && (dest || format_option)) {
            unknown_option(command, arg);
        }
        var value: const u8[:] = inline_value;
        let offset = if starts_with(arg, "-qo") { 3 } else { 2 };
        if short && arg.len > offset && !eq { value = arg[offset..]; }
        else if !eq {
            if i == argv.len || (argv[i].len > 1 && starts_with(argv[i], "-") && !(inspect && option == "--base-revision" && gem_is_digit(argv[i][1]))) { usage(route, str("argument ", option, ": expected one argument")); }
            value = argv[i]; i++;
        }
        if command_word(command.directories, option) { check_directory(command, option, value); }
        if extra {
            if option != "--table" && rule.kind != "many" { single(option, route); }
            if option == "--filter-id" {
                if trim(value).len == 0 { usage(route, "argument --filter-id: give a pattern, or use --all to select every row"); }
                id_filter = value; continue;
            }
            if trim(value).len == 0 { usage(route, str("argument ", option, ": expected a non-blank value")); }
            if option == "--limit" || option == "--batch-size" {
                let count, ok = parse_int(value);
                if !ok || count < 1 || (option == "--batch-size" && count > 50) { usage(route, str("argument ", option, ": invalid count")); }
            }
            if option == "--topic" && value == "gem" { topic_gem = true; }
            if option == "--state-dir" { state = value; }
            if option == "--cache-dir" { cache.directory = value; }
            else if option == "--table" { cache.tables.push(value); }
            else if option == "--patch" {
                if !build_number(value) { usage(route, "argument --patch: expected dotted numbers"); }
                cache.patch = value;
            }
            else if option == "--sha256" { approved = value; }
            else if option == "--wiki-titles" { title_snapshot = value; }
            else if option == "--wiki-snapshot" { wiki_snapshot = value; }
            else if option == "--gem" { usage(route, "For a PoE 2 gem, use 'pypoe gem export NAME'"); }
            else if option == "--output-dir" || option == "--output" || short { destination_arg = value; folder = option == "--output-dir"; }
            continue;
        }
        if image_option && wiki != "map" {
            if trim(value).len == 0 { usage(route, str("argument ", option, ": expected a non-blank value")); }
            single(option, route);
            if option == "--images-dir" { map_opts.images = value; }
            else if value == "dds" || value == "png" || value == "md5sum" { map_opts.image_format = value; }
            else { usage(route, "Choose an image format: dds, png or md5sum."); }
            continue;
        }
        if map_option {
            if trim(value).len == 0 { usage(route, "Expected nonblank option; use --kind series to list series"); }
            if option == "--kind" {
                if value != "item" && value != "atlas" && value != "series" { usage(route, "Expected item, atlas or series"); }
                map_opts.kind = value;
            } else {
                if map_opts.series.len > 0 {
                    let previous = if map_opts.by_id { "--series-id" } else { "--series" };
                    if option != previous { usage(route, str("argument ", option, ": not allowed with argument ", previous)); }
                    usage(route, "Select once with --series or --series-id");
                }
                map_opts.series = value; map_opts.by_id = option == "--series-id";
            }
            continue;
        }
        if trim(value).len == 0 {
            if route == "table export" && option == "--language" { fail("Invalid language ''."); }
            if option == "--filter-id" && (wiki == "mod" || wiki == "monster" || wiki == "area" || wiki == "passive" || wiki == "mastery") {
                usage(route, "argument --filter-id: give a pattern, or use --all to select every row");
            }
            usage(route, str("argument ", if short || option == "--output" { "-o/--output" } else { option }, ": expected a non-blank value"));
        }
        // Offline unique commands intentionally don't load game configuration.
        if option == "--config" { single(option, route); profile = value; continue; }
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
            if option == "--id" { gem.choose_gem(route, GemSelector.Id { value }); }
            else if option == "--effect" { gem.effect = value; }
            else if option == "--article" { gem.article = value; }
            else { gem.revision = value; }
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
            else if option == "--class" { if class_ids.len > 0 { usage(route, "argument --class: not allowed with argument --class-id"); } classes.push(value); }
            else if option == "--class-id" { if classes.len > 0 { usage(route, "argument --class-id: not allowed with argument --class"); } class_ids.push(value); }
            else { single(option, route); filter = value; }
            continue;
        }
        if game_option {
            single(option, route);
            if value != "1" && value != "2" { usage(route, "Expected --game 1 or 2"); }
            opts.game_id = if value == "1" { 1 } else { 2 };
            continue;
        }
        if local || table_option {
            single(option, route);
            if option == "--data-dir" {
                if (any(value) { it < 32 || it == 127 }) { usage(route, "argument --data-dir: invalid control character"); }
                folder_opt = value;
            }
            else if option == "--language" {
                if (inspect || wiki.len > 0 || route == "item" || route == "gem") && wiki != "map" && wiki != "mastery" && !valid_language(value) {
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
            output = true; folder = directory; destination_arg = value;
        }
    }
    let raw_target = if destination_arg.len == 0 { "-" } else { destination_arg };
    if help || (command.children.len > 0 && command.program != "pypoe tui") { write_stdout(command.text); return; }
    if operands.len == 2 && command.required.len > 0 && operands[0] == "wiki" {
        command_error(command, str("missing ", command.required));
    }
    if opts.game_id == 1 && (exporting || route == "batch export") && patch_opt.len > 0 && folder_opt.len > 0 {
        usage(route, "For PoE 1, use --patch or --data-dir, not both.");
    }
    if wiki == "item" && patch_opt.len > 0 && folder_opt.len > 0 { usage(route, "use --patch or --data-dir"); }
    if route == "build verify" || route == "build download" {
        if operands.len > 2 { command_error(command, "Unexpected build operand."); }
        cache.game_id = opts.game_id;
    }
    if offline && (route == "build download" || live || upstream || allow_download || route == "wiki publish" || route == "wiki verify" || route == "wiki login") {
        command_error(command, "This action requires network access and cannot be used with --offline.");
    }
    if route == "wiki publish" && approved.len == 0 { command_error(command, "missing --sha256"); }
    if (route == "wiki compare" || route == "wiki audit") && live == (wiki_snapshot.len > 0) { command_error(command, "Choose --live or --wiki-snapshot FILE."); }
    if every && topic_gem { command_error(command, "Choose individual gem pages instead of --all."); }
    if latest && cache.patch.len > 0 { command_error(command, "Choose --latest or --patch."); }
    if route == "tui table" && folder_opt.len == 0 { command_error(command, "missing --data-dir"); }
    if map_opts.image_format.len > 0 && map_opts.images.len == 0 { usage(route, "--image-format requires --images-dir DIR"); }
    if route == "gem package" && !folder { command_error(command, "missing --output-dir"); }
    if route == "table catalog" {
        if operands.len > 2 { usage("table catalog", str("unrecognized arguments: ", operands[2])); }
        if !folder { usage("table catalog", "Choose --output-dir DIR for the catalog."); }
    }
    if wiki == "gem" || route == "gem inspect" || route == "gem package" { let query = gem.gem_query(route); }
    if !Dispatch(ParsedCommand { command.program, operands[..], ids[..], quiet, route == "wiki publish", english_links, folder_opt, raw_target, state, cache.directory, gem, wiki, opts.game_id, rows, every, patch_opt }) { return; }
    if route == "build download" {
        resolved_build = if latest { current_patch(cache.game_id) } else { str(cache.build_patch()) };
        cache.patch = resolved_build[..];
        let root = cache.cache_root();
        download_build(root, cache, force, false);
        write_stdout(str("cache ready: ", root, "\n"));
        return;
    }
    if route == "build verify" { verify_cache(cache); return; }
    if route == "tui" || route == "tui table" {
        if folder_opt.len > 0 && !is_dir(local_path(folder_opt)) { fail(str("Cannot read data directory: ", folder_opt)); }
        let example = if route == "tui" { str("pypoe unique find hail") } else { str("pypoe table find Item --game ", opts.game_id) };
        fail(str("The browser requires an interactive terminal. Try: ", example));
    }
    if route == "batch export" {
        var document: u8[>..] = [];
        let config = load_profile(profile, document);
        let selection = Selection { folder_opt, language_opt, patch_opt, profile, debug };
        let root = table_root(opts.game_id, selection, config);
        if !is_dir(root) { fail(str("Cannot read game data from ", root)); }
        if operands.len != 2 { usage(route, "Unexpected batch operand."); }
        let batch_dir: u8[>..] = if folder { local_path(raw_target) } else { str("") };
        let rc = batch_export(root, table_build(root, patch_opt), language_name(setting(config, "language")), opts.game_id, batch_dir, title_snapshot, fail_fast, quiet);
        if rc != 0 { exit(rc); } return;
    }
    if wiki == "module" && operands.len == 3 {
        let options = "minimap monster ot packs gemtags keywords tags bestiary blight crafting-bench delve harvest heist mercenaries pantheon synthesis";
        if !command_word(options, operands[2]) { usage(route, str("invalid choice: '", operands[2], "'", command_hint(options, operands[2], ""))); }
    }
    if route == "schema generate" {
        if (operands.len == 3) == upstream || operands.len > 3 { usage(route, "Choose one of --upstream or SOURCE."); }
        if upstream || find(operands[2], "://") >= 0 {
            if offline { usage(route, "Cannot download a schema with --offline."); }
            fail("Provide a local schema file for native generation.");
        }
        schema_generate(opts.game_id, operands[2], local_path(raw_target)); return;
    }
    if route == "site export" || starts_with(route, "wiki ") {
        fail(str(command.program, " is unavailable in this native build."));
    }
    if route == "config" { config_command(operands[1..], profile); return; }
    if exporting && language_opt.len > 0 && opts.game_id == 1
        && (wiki == "mod" || wiki == "item" || wiki == "area" || wiki == "ascendancy" || wiki == "module") {
        usage(route, str("--language for ", route, " is PoE 2 only. For PoE 1 use --config FILE."));
    }
    let source = Selection { folder_opt, language_opt, patch_opt, profile, debug };
    if route == "table catalog" { catalog_tables(source, quiet, local_path(raw_target)); return; }
    if route == "gem check" { gem_check(source, audit, local_path(raw_target), quiet); return; }
    if wiki == "gem" || route == "gem inspect" || route == "gem package" {
        gem_command(source, gem, route, local_path(raw_target), folder, quiet, allow_download);
        return;
    }
    if wiki.len > 0 {
        let request = WikiRequest { wiki, opts.game_id, operands[2..], ids[..], classes[..], class_ids[..], filter, every, id_filter, english_links };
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
    let path = local_path(if custom { raw_path } else { "pypoe/resources/poe2/poe2db_uniques.json" });
    let target = local_path(raw_target);
    let starting = operands.len > 0 && operands[0] == "start";
    if starting && operands.len > 3 { usage("start", "Quote a name or search phrase as one argument. "); }
    if !starting && (operands.len < 2 || operands[0] != "unique" || (!exporting && operands[1] != "find")) { usage(route, "Expected unique find or export"); }
    if exporting {
        if every == (operands.len > 2) { usage(route, "Give one or more unique names, or use --all"); }
        for name in operands[2..] { if trim(name).len == 0 { usage(route, "argument NAME: expected a non-blank value"); } }
    } else if operands.len > 3 { usage(route, str("unrecognized arguments: ", operands[3], "\nQuote a name or search phrase as one argument. ")); }
    with_uniques(path, custom) { root, records, choices, lookup =>
        if starting { guide(choices, records, operands[1..], source, offline); return; }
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
    };
}
