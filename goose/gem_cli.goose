import std;
import os;
import gem_package;

extern fn valid_utf8_bytes(bytes: const u8[:]) -> i32;

enum GemSelector {
    Unset,
    Name { value: const u8[:] },
    Id { value: const u8[:] },
    All,
}

struct GemArguments {
    selector: GemSelector = GemSelector.Unset,
    effect:   const u8[:] = "",
    article:  const u8[:] = "",
    revision: const u8[:] = "",
}

fn selector_label(selection: GemSelector) -> const u8[:] {
    return match selection { Unset => "", Name => "NAME", Id => "--id", All => "--all" };
}

fn choose_gem(g: GemArguments&, route: u8[:], selection: GemSelector) {
    let old = selector_label(g.selector);
    let next = selector_label(selection);
    if old.len > 0 && old != next { usage(route, str("argument ", next, ": not allowed with argument ", old)); }
    if old == "NAME" {
        match selection {
            Name n => {
                write_stderr(str("pypoe ", route, ": unrecognized arguments: ", n.value,
                    "\nQuote a name or search phrase as one argument. Try: pypoe ", route, " --help\n"));
                exit(2);
            },
            _ => {},
        }
    }
    g.selector = selection;
}

fn gem_query(g: GemArguments&, route: u8[:]) -> const u8[:] {
    match g.selector {
        Name n => {
            if trim(n.value).len == 0 || starts_with(folded(n.value), "metadata/") {
                usage(route, "Give one gem name or use --id Metadata/… for an exact game ID.");
            }
            return n.value;
        },
        Id id => {
            if !starts_with(id.value, "Metadata/") || trim(id.value["Metadata/".len..]).len == 0 {
                usage(route, "--id needs the exact Metadata/... identifier.");
            }
            return id.value;
        },
        All => { return ""; },
        Unset => {
            if route == "gem package" {
                usage(route, "Give a gem name or --id Metadata/….");
            } else if route == "gem inspect" {
                write_stderr("pypoe gem inspect: one of the arguments NAME --id is required\nExample: pypoe gem inspect \"Ice Nova\"\n");
            } else {
                write_stderr("pypoe gem export: one of the arguments NAME --id --all is required\nExample: pypoe gem export -o ice.wiki \"Ice Nova\"\n");
            }
            exit(2);
        },
    }
}

// Limit profile, version and index ownership to one command. With a local
// directory and an explicit language the ambient profile is never consulted.
struct GemBuild { root: const u8[:], build: const u8[:], lang: const u8[:], digest: const u8[:] }

fn gem_command(options: Selection&, g: GemArguments&, route: u8[:], target: u8[:], folder: bool, quiet: bool, download: bool = false) {
    let query = g.gem_query(route);
    let every = query.len == 0;
    let package = route == "gem package";
    if package && (every || !folder) { usage(route, "Choose one gem and --output-dir DIR."); }
    if every && (!folder || g.effect.len > 0) { usage(route, "Use --all with --output-dir DIR and no --effect."); }
    if !package && !every && folder { usage(route, "--output-dir requires --all. For one gem, use -o FILE."); }
    if !package && !every && target != "-" && is_dir(target) { fail(str("Expected an output file, found a directory: ", target)); }
    if (every || package) && destination_state(terminated(target), terminated("")) == 1 { fail(str("Gem output already exists: ", target)); }
    var article: u8[>..] = [];
    if route == "gem inspect" {
        if g.revision.len > 0 {
            let revision, ok = parse_int(g.revision);
            if !ok { usage(route, str("argument --base-revision: invalid int value: ", gem_repr(g.revision))); }
            if g.article.len == 0 { usage(route, "--base-revision requires --article"); }
            if revision <= 0 { usage(route, "--base-revision must be positive"); }
        }
        let input = local_path(g.article);
        if g.article.len > 0 && target != "-" && destination_state(terminated(target), terminated(input)) == 2 {
            fail("The report output must be separate from the article");
        }
        if target != "-" { check_output(target); }
        if g.article.len > 0 {
            if !read_file(input, article) { fail(str("Cannot read ", input)); }
            if valid_utf8_bytes(article) == 0 { fail("Article must be valid UTF-8."); }
        }
    }
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.language.len == 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    let root = table_root(2, options, config);
    var digest: u8[>..] = [];
    let build = pinned_build(root, options.patch, digest);
    let language = language_name(if options.language.len > 0 { options.language } else { setting(config, "language") });
    let client = GemBuild { root, build, language, digest };
    if package { gem_package(client, query, g.effect, target, quiet, options.debug, download); }
    else if route == "gem inspect" { gem_inspect(client, query, g, article, target, quiet); }
    else if every { export_all_gems(client, target, quiet, options.debug); }
    else { gem_export(client, query, g.effect, target, quiet, options.debug); }
}
