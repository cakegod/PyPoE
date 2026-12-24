import std;
import binary;
import os;
import dictionary;
import source from "../source";

struct TableOptions {
    game_id: i64, compact: bool, objects: bool, ascii_only: bool, virtual: bool, lengths: bool, parquet: bool,
}

fn find_tables(opts: TableOptions&, patch: u8[:], args: const u8[:][:]) {
    if patch.len > 0 && !build_number(patch) { fail("Invalid patch version."); }
    if args.len > 1 { usage("table find", "Quote a name or search phrase as one argument."); }
    if patch.len > 0 && opts.game_id == 1 { usage("table find", "Table names vary by patch only for PoE 2."); }
    let build = if patch.len > 0 { patch } else { embed_file("../data/default-build") };
    let tables = game::catalog(opts.game_id, build);
    var choices: Choice[>..] = [];
    var keys:    u8[>..]     = [];
    table_choices(tables, keys, choices);
    let hits = search(choices, choices.len, if args.len == 1 { args[0] } else { "" }, true);
    for hit in hits { print(choices[hit.index].name); }
}

fn table_choices(tables: game::TableSpec[:], keys: u8[>..]&, choices: Choice[>..]&) {
    for table, i in tables {
        let start = keys.len;
        keys.append(folded(table.name));
        choices.push(Choice { table.name, i, keys[start..] });
    }
}

extern fn shadow(target: const u8[:], source: const u8[:], directory: i32) -> i32;
extern fn begin_tables(target: const u8[:], directory: i32) -> i32;
extern fn finish_tables() -> i32;

fn table_root(id: i64, options: Selection&, config: Profile&) -> u8[>..] {
    if options.root.len > 0 { return local_path(options.root); }
    if id == 2 { return source_folder(options.root, config, options.patch); }
    if options.patch.len > 0 { return str(".cache/pypoe/", options.patch); }
    let configured = setting(config, "ggpk_path");
    if configured.len > 0 { return local_path(configured); }
    return steam_install(1);
}

fn table_build(root: u8[:], patch: u8[:]) -> u8[>..] {
    let choice = source::client_build(root, patch);
    if choice.failed { fail(choice.text); }
    return source::copy_text(choice.text[..]);
}

struct Request { spec: game::TableSpec, path: const u8[:] }

fn selection(specs: game::TableSpec[:], args: const u8[:][:], every: bool, names: u8[>..]&) -> Request[>..] {
    var result: Request[>..] = [];
    if every {
        for spec in specs { result.push(Request { spec, spec.name }); }
        return result;
    }
    for arg in args {
        let start = names.len;
        format_replaced(names, arg, "\\", "/");
        let path = names[start..];
        if !storage::safe(path) { fail(str("Invalid table path: ", path)); }
        let parts = split(path, '/');
        var stem = parts[parts.len - 1];
        for suffix in [".datc64", ".dat64", ".dat"] {
            if ends_with(stem, suffix) { stem = stem[..stem.len - suffix.len]; break; }
        }
        let key = str(folded(stem), ".dat");
        var found = false;
        for spec in specs {
            if folded(spec.name) != key { continue; }
            found = true;
            var duplicate = false;
            for &previous in result {
                if previous.spec.name != spec.name { continue; }
                duplicate = true;
                if parts.len > 1 {
                    if contains(previous.path, '/') && previous.path != path {
                        fail(str("Conflicting paths for ", spec.name, ": '", previous.path, "' and '", path, "'. Export them separately to different files or directories."));
                    }
                    previous.path = path;
                }
                break;
            }
            if !duplicate { result.push(Request { spec, path }); }
            break;
        }
        if !found {
            var choices: Choice[>..] = [];
            var keys:    u8[>..]     = [];
            table_choices(specs, keys, choices);
            fail(str("Table(s) not in the specification: ", path, ".", suggestion(choices, key), " Run 'pypoe table find' to see available names."));
        }
    }
    sort(result) { a, b => compare(a.spec.name, b.spec.name) < 0 };
    return result;
}

fn export_tables(options: Selection&, opts: TableOptions&, args: const u8[:][:], every: bool, target: u8[:], folder: bool, quiet: bool) {
    if every == (args.len > 0) { usage("table export", "Give one or more table names, or use --all"); }
    if opts.parquet && (opts.compact || opts.lengths || opts.objects || opts.ascii_only || opts.virtual) { usage("table export", "JSON output options cannot be used with Parquet"); }
    if opts.parquet != folder { usage("table export", "Use --output-dir for Parquet and --output for JSON"); }
    if options.patch.len > 0 && !build_number(options.patch) { fail("Invalid patch version."); }
    let printing = target == "-" && !folder;
    if printing && legacy_stdout() { opts.ascii_only = true; }
    if !printing && !folder && is_dir(target) { fail(str("Expected an output file, found a directory: ", target)); }
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.language.len == 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    let root = table_root(opts.game_id, options, config);
    let build = table_build(root, options.patch);
    let requested = if options.language.len > 0 { options.language } else { setting(config, "language") };
    let custom = storage::safe(requested) && !contains(requested, '/') && (is_dir(str(root, "/Data/", requested)) || (opts.game_id == 2 && is_dir(str(root, "/Data/Balance/", requested))));
    let language = if custom { requested } else { language_name(trim(requested)) };
    let specs = game::catalog(opts.game_id, build);
    var names: u8[>..] = [];
    let selected = selection(specs, args, every, names);
    if !printing { check_output(target); }
    let directory: i32 = if folder { 1 } else { 0 };
    if !printing {
        fn protect(path: u8[:]) {
            if shadow(terminated(target), terminated(str(root, "/", path)), directory) != 0 { fail(str("Output would shadow game data at ", path, ". Choose a separate destination.")); }
        }
        for path in ["Content.ggpk", "manifest.json", "Bundles2/_.index.bin"] { protect(path); }
        for &req in selected { for path in game::candidates(req.spec.name, req.path, opts.game_id, language) { protect(path); } }
    }
    if !quiet {
        let version = if build.len > 0 { build } else { "base layout, use --patch BUILD to specify a version" };
        let schema = if opts.game_id == 2 { str("PoE 2 ", version) } else { str("PoE 1") };
        write_stderr(str("DAT schema: ", schema, " (", language, ")\nReading DAT tables from ", root, "\n"));
    }
    var paths:        u8[][>..] = [];
    var alternatives: u8[][>..] = [];
    for &req in selected {
        for path, i in game::candidates(req.spec.name, req.path, opts.game_id, language) {
            if i == 0 { paths.push(copy(path)); }
            else { alternatives.push(copy(path)); }
        }
    }
    paths.append(alternatives);
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index, selected.len) { fail("Could not read the bundle index."); }
    if begin_tables(terminated(target), directory) == 0 { fail("Cannot stage table output."); }
    let loose_json = !opts.parquet && !file_exists(str(root, "/Content.ggpk"));
    var count = 0;
    for &req in selected {
        var found = false;
        let candidates = game::candidates(req.spec.name, req.path, opts.game_id, language);
        for path in candidates {
            if loose_json && storage::safe(path) && index.bundle_number(path) < 0
                && windowed_json(root, path, req.spec, opts, count == 0) {
                count++;
                found = true;
                break;
            }
            var data: u8[>..] = [];
            var present = false;
            if !storage::load_checked(root, path, index, data, present) {
                if present { unreadable_table(index, root, path, opts.game_id, build, language, every); }
                continue;
            }
            let word = if ends_with(path, ".dat") { 4 } else { 8 };
            let name = req.spec.name;
            let columns = game::layout(req.spec.description, word);
            let table = game::open_dat(data, columns, word);
            if table.width == 0 { fail(str("Cannot decode ", path, ": unexpected DAT layout.")); }
            if folder { write_parquet(table, name); }
            else { write_json(table, req.spec, opts, count == 0); }
            count++;
            found = true;
            break;
        }
        if !found && !every {
            var message = str("Table \"", req.path, "\" not found. Looked for: ");
            for path, i in candidates {
                if i > 0 { message.append(", "); }
                message.append(path);
            }
            format(message, ". (root: ", root, ")");
            fail(message);
        }
    }
    if count == 0 { fail(str("No tables found in ", root, ". Check the selected game and data directory.")); }
    if !folder { output(if opts.compact { "]\n" } else { "\n]\n" }); }
    if finish_tables() == 0 { fail(str("Could not publish ", target)); }
    if !printing && !quiet { write_stderr(str("Wrote ", count, if folder { " Parquet file(s)" } else { " table(s)" }, " to \"", target, "\"\n")); }
}

fn grouped_int(out: u8[>..]&, value: i64) {
    let text = str(value);
    for c, i in text {
        if i > 0 && (text.len - i) % 3 == 0 { out.push(','); }
        out.push(c);
    }
}

fn cleanup_catalog(stage: u8[>..], drafts: u8[>..], data: u8[>..]) {
    var names: u8[>..] = [];
    if list_dir(data[..], names) {
        for name in split(names[..], '\n') {
            if name.len > 0 { delete_file(str(data[..], "/", name)); }
        }
    }
    delete_dir(data[..]);
    let tables = str(drafts[..], "/tables.json");
    let catalog = str(drafts[..], "/catalog.lua");
    if file_exists(tables) { delete_file(tables); }
    if file_exists(catalog) { delete_file(catalog); }
    delete_dir(drafts[..]);
    delete_dir(stage[..]);
}

fn catalog_tables(options: Selection&, quiet: bool, target: u8[:], attest: bool = false) {
    if target == "-" || target.len == 0 { usage("table catalog", "Choose --output-dir DIR for the catalog."); }
    check_output(target);
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    var root: u8[>..] = [];
    if options.root.len > 0 {
        let picked = source::local_path_checked(options.root);
        if picked.failed { fail(picked.text); }
        root.clear(); root.append(picked.text[..]);
    } else {
        root = table_root(2, options, config);
    }
    let choice = source::gem_source(root[..], options.patch);
    if choice.failed { fail(choice.text); }
    let patch = choice.text[..];
    let pinned = source::pinned_index(root[..], patch);
    if pinned.failed { fail(pinned.text); }
    if pinned.text.len != 64 { fail("Unexpected index digest length."); }
    var ctx = source::DataContext {};
    let context_error = source::init_context(ctx, root[..], "English", patch[..], 2);
    if context_error.len > 0 { fail(context_error); }
    let spec_error = source::resolve_specification(ctx);
    if spec_error.len > 0 { fail(spec_error); }
    var parent = 0;
    for c, i in target { if c == '/' { parent = i + 1; } }
    for c, i in target[..parent] {
        if c == '/' && i > 0 && !make_dir(target[..i]) {
            fail("A parent is not a folder. Choose a different path.");
        }
    }
    var template: u8[>..] = [];
    template.append(target[..parent]);
    template.append(".pypoe-XXXXXX");
    var staging = terminated(template[..]);
    if stage_folder(staging) == 0 { fail(str("Cannot create a temporary folder for ", target)); }
    let stage = staging[..staging.len - 1];
    let drafts = str(stage, "/drafts");
    let data = str(drafts, "/data");
    if !make_dir(drafts) {
        delete_dir(stage);
        fail(str("Cannot create a temporary folder for ", target));
    }
    var catalog = release::Catalog {};
    let input = release::BuildInput {
        root:     root[..],
        output:   drafts[..],
        build:    ctx.spec_build[..],
        game_id:  ctx.game,
        language: ctx.language[..],
        indexed:  true,
    };
    let build_error = release::build_client_catalog(input, catalog);
    if build_error.len > 0 {
        cleanup_catalog(stage, drafts[..], data[..]);
        fail(build_error);
    }
    let status = publish_new(terminated(drafts[..]), terminated(target));
    if status != 0 {
        cleanup_catalog(stage, drafts[..], data[..]);
        if status == 1 { fail(str(target, " already exists. Choose a new destination.")); }
        fail(str("Export incomplete. Could not save ", target));
    }
    delete_dir(stage);
    var ready = 0;
    var failures = 0;
    for outcome in catalog.outcomes {
        if outcome.issue == 0 { ready++; }
        else if outcome.issue >= 2 { failures++; }
    }
    var unindexed = 0;
    var seen = dictionary<const u8[:], bool> {};
    for item in catalog.unindexed {
        if seen.get(item.table) { continue; }
        seen.insert(item.table, true);
        unindexed++;
    }
    if attest {
        // Private worker protocol: only a validated patch and two hex digests.
        print(catalog.build[..], "\t", pinned.text[..], "\t", catalog.layout_digest[..]);
    }
    if !quiet {
        var formatted: u8[>..] = [];
        grouped_int(formatted, ready);
        write_stderr(str("Saved ", formatted[..], " tables to ", target, "\n"));
        if unindexed > 0 {
            write_stderr(str("Check tables.json for ambiguous or missing keys in ", unindexed, " tables.\n"));
        }
        if failures > 0 || ready == 0 {
            write_stderr(str("Check ", target, "/tables.json for unreadable or missing tables.\n"));
        }
    }
    if failures > 0 || ready == 0 { exit(1); }
}
