import std;
import binary;
import os;

struct TableOptions {
    game_id: i64, compact: bool, objects: bool, ascii_only: bool, virtual: bool, lengths: bool, parquet: bool,
}

struct TableSpec { name: const u8[:], header: i64 }

fn catalog(game_id: i64, patch: u8[:]) -> TableSpec[>..] {
    let source = embed_file("../.cache/goose/tables.tsv");
    var result: TableSpec[>..] = [];
    var latest: const u8[:]    = "";
    let lines = split(source, '\n');
    for line in lines {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if game::at_least(patch, version) { latest = version; }
    }
    for line in lines {
        if line.len < 3 || line[0] != '0' + game_id { continue; }
        let version, entry, ok = split_once(line[2..], '\t');
        if version != latest { continue; }
        let name, index, present = split_once(entry, '\t');
        let offset, valid = parse_int(index);
        if !valid { fail("Invalid schema catalogue."); }
        result.push(TableSpec { name, offset });
    }
    return result;
}

fn find_tables(opts: TableOptions&, patch: u8[:], args: const u8[:][:]) {
    if patch.len > 0 && !build_number(patch) { fail("Invalid patch version."); }
    if args.len > 1 { usage("table find", "Quote a name or search phrase as one argument."); }
    if patch.len > 0 && opts.game_id == 1 { usage("table find", "Table names vary by patch only for PoE 2."); }
    let build = if patch.len > 0 { patch } else { embed_file("../.cache/goose/default-build") };
    let tables = catalog(opts.game_id, build);
    var choices: Choice[>..] = [];
    var keys:    u8[>..]     = [];
    for table, i in tables {
        let start = keys.len;
        keys.append(folded(table.name));
        choices.push(Choice { table.name, i, keys[start..] });
    }
    let hits = search(choices, choices.len, if args.len == 1 { args[0] } else { "" });
    for hit in hits { print(choices[hit.index].name); }
    if hits.len == 0 { print(""); }
}

extern fn shadow(target: const u8[:], source: const u8[:], directory: i32) -> i32;
extern fn begin_tables(target: const u8[:], directory: i32) -> i32;
extern fn finish_tables() -> i32;

fn table_root(id: i64, options: Selection&, config: u8[:]) -> u8[>..] {
    if options.root.len > 0 { return local_path(options.root); }
    if id == 2 { return source_folder(options.root, config, options.patch); }
    if options.patch.len > 0 { return str(".cache/pypoe/", options.patch); }
    let configured = setting(config, "ggpk_path");
    if configured.len > 0 { return local_path(configured); }
    let steam = steam_install(1);
    if steam.len == 0 { fail("Provide --data-dir DIR to read local game files."); }
    return steam;
}

fn table_build(root: u8[:], patch: u8[:]) -> u8[>..] {
    let path = str(root, "/manifest.json");
    if file_exists(path) {
        var text: u8[>..] = [];
        if !read_file(path, text) { fail(str("Cannot read ", path)); }
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let manifest, err = json::parse(text, doc, decoded);
        guard manifest else { fail(str("Invalid patch manifest: ", err)); return str(""); }
        let build = field(manifest, "patch");
        if !build_number(build) { fail("Invalid patch manifest: missing build number."); }
        if patch.len > 0 && patch != build { fail(str("Requested build ", patch, ", cache contains ", build)); }
        return str(build);
    }
    if patch.len > 0 { return str(patch); }
    let parts = split(root, '/');
    let last = parts[parts.len - 1];
    if build_number(last) { return str(last); }
    return str("");
}

struct Request { spec: TableSpec, path: const u8[:] }

fn selection(specs: TableSpec[:], args: const u8[:][:], every: bool, names: u8[>..]&) -> Request[>..] {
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
        if !found { fail(str("Table(s) not in the specification: ", path, ". Run 'pypoe table find' to see available names.")); }
    }
    sort(result) { a, b => compare(a.spec.name, b.spec.name) < 0 };
    return result;
}

fn candidates(request: Request&, id: i64, language: u8[:]) -> u8[][>..] {
    var paths: u8[][>..] = [];
    if contains(request.path, '/') { paths.push(str(request.path)); return paths; }
    let stem = request.spec.name[..request.spec.name.len - 4];
    for local in [true, false] {
        if local && language == "English" { continue; }
        for prefix in ["Data/Balance/", "Data/"] {
            if id == 1 && prefix != "Data/" { continue; }
            for suffix in [".datc64", ".dat64", ".dat"] {
                if suffix == ".dat" && ends_with(request.path, "64") { continue; }
                let file = str(prefix, if local { language } else { "" }, if local { "/" } else { "" }, stem, suffix);
                paths.push(copy(file));
            }
        }
    }
    return paths;
}

fn export_tables(options: Selection&, opts: TableOptions&, args: const u8[:][:], every: bool, target: u8[:], folder: bool, quiet: bool) {
    if every == (args.len > 0) { usage("table export", "Give one or more table names, or use --all"); }
    if opts.parquet && (opts.compact || opts.lengths || opts.objects || opts.ascii_only || opts.virtual) { usage("table export", "JSON output options cannot be used with Parquet"); }
    if opts.parquet != folder { usage("table export", "Use --output-dir for Parquet and --output for JSON"); }
    if options.patch.len > 0 && !build_number(options.patch) { fail("Invalid patch version."); }
    let printing = target == "-" && !folder;
    var config: u8[>..] = [];
    if options.language.len == 0 || options.root.len == 0 {
        let profile = local_path(if options.config.len > 0 { options.config } else { "~/.PyPoE/exporter.conf" });
        if file_exists(profile) && !read_file(profile, config) { fail("Cannot read config."); }
    }
    let root = table_root(opts.game_id, options, config);
    let build = table_build(root, options.patch);
    let requested = if options.language.len > 0 { options.language } else { setting(config, "language") };
    let custom = storage::safe(requested) && !contains(requested, '/') && (is_dir(str(root, "/Data/", requested)) || (opts.game_id == 2 && is_dir(str(root, "/Data/Balance/", requested))));
    let language = if custom { requested } else { language_name(trim(requested)) };
    let specs = catalog(opts.game_id, build);
    var names: u8[>..] = [];
    let selected = selection(specs, args, every, names);
    if !printing { check_output(target); }
    let directory: i32 = if folder { 1 } else { 0 };
    if !printing {
        fn protect(path: u8[:]) {
            if shadow(terminated(target), terminated(str(root, "/", path)), directory) != 0 { fail(str("Output would shadow game data at ", path, ". Choose a separate destination.")); }
        }
        for path in ["Content.ggpk", "manifest.json", "Bundles2/_.index.bin"] { protect(path); }
        for &req in selected { for path in candidates(req, opts.game_id, language) { protect(path); } }
    }
    if !quiet {
        let version = if build.len > 0 { build } else { "base layout, use --patch BUILD to specify a version" };
        let schema = if opts.game_id == 2 { str("PoE 2 ", version) } else { str("PoE 1") };
        write_stderr(str("DAT schema: ", schema, " (", language, ")\nReading DAT tables from ", root, "\n"));
    }
    var paths:        u8[][>..] = [];
    var alternatives: u8[][>..] = [];
    for &req in selected {
        for path, i in candidates(req, opts.game_id, language) {
            if i == 0 { paths.push(copy(path)); }
            else { alternatives.push(copy(path)); }
        }
    }
    paths.append(alternatives);
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index, selected.len) { fail("Could not read the bundle index."); }
    if begin_tables(terminated(target), directory) == 0 { fail("Cannot stage table output."); }
    var count = 0;
    for &req in selected {
        var found = false;
        for path in candidates(req, opts.game_id, language) {
            var data: u8[>..] = [];
            var present = false;
            if !storage::load_checked(root, path, index, data, present) {
                if present { fail(str("Cannot read ", path, ". Check the local file or indexed bundle.")); }
                continue;
            }
            let word = if ends_with(path, ".dat") { 4 } else { 8 };
            let name = req.spec.name;
            let columns = game::schema(opts.game_id, build, name[..name.len - 4], word);
            let table = game::open_dat(data, columns, word);
            if table.width == 0 { fail(str("Cannot decode ", path, ": unexpected DAT layout.")); }
            if folder { write_parquet(table, name); }
            else { write_json(table, req.spec, opts, count == 0); }
            count++;
            found = true;
            break;
        }
        if !found && !every { fail(str("Cannot find table ", req.spec.name, " in ", root)); }
    }
    if count == 0 { fail(str("No tables found in ", root, ". Check the selected game and data directory.")); }
    if !folder { output(if opts.compact { "]\n" } else { "\n]\n" }); }
    if finish_tables() == 0 { fail(str("Could not publish ", target)); }
    if !printing && !quiet { write_stderr(str("Wrote ", count, if folder { " Parquet file(s)" } else { " table(s)" }, " to \"", target, "\"\n")); }
}
