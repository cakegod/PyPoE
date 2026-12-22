import std;
import os;
import dictionary;

struct WikiRequest {
    topic: const u8[:], game_id: i64, names: const u8[:][:], ids: const u8[:][:], classes: const u8[:][:], class_ids: const u8[:][:], filter: const u8[:], every: bool,
}
struct Page { label: const u8[:], body: const u8[:], hold: const u8[:], out: const u8[:] }
root struct Drafts { text: u8[>..], pages: Page[>..] }

fn page(out: Drafts&, label: u8[:], body: u8[:]) {
    page_review(out, label, body, "", "");
}
fn page_review(out: Drafts&, label: u8[:], body: u8[:], hold: u8[:], name: u8[:]) {
    let first = out.text.len;
    out.text.append(label);
    let second = out.text.len;
    out.text.append(body);
    let third = out.text.len;
    out.text.append(hold);
    let fourth = out.text.len;
    out.text.append(name);
    out.pages.push(Page { out.text[first..second], out.text[second..third], out.text[third..fourth], out.text[fourth..] });
}

fn review_text(text: u8[:]) -> u8[>..] {
    var out: u8[>..] = [];
    let hex = "0123456789abcdef";
    for c in text {
        if c == '\n' { out.append("\\n"); }
        else if c == '\r' { out.append("\\r"); }
        else if c == '\t' { out.append("\\t"); }
        else if c < 32 || c == 127 { out.append("\\x"); out.push(hex[c / 16]); out.push(hex[c % 16]); }
        else { out.push(c); }
    }
    return out;
}

fn count_text(n: i64) -> u8[>..] {
    let raw = str(n);
    if raw.len <= 3 { return raw; }
    var out: u8[>..] = [];
    var lead = raw.len % 3;
    if lead == 0 { lead = 3; }
    for c, i in raw {
        if i > 0 && (i - lead) % 3 == 0 { out.push(','); }
        out.push(c);
    }
    return out;
}

fn report_reviews(out: Drafts&, debug: bool) -> i64 {
    var held = 0;
    for p in out.pages {
        if p.hold.len == 0 { continue; }
        held++;
        if held <= 5 || debug {
            var line = str("Review ");
            line.append(review_text(str(p.out, " · ", p.hold)));
            line.push('\n');
            write_stderr(line);
        }
    }
    if held > 5 && !debug {
        write_stderr(str("Review needed for ", count_text(held), " drafts. Use --debug for all reasons.\n"));
    }
    return held;
}

fn review_filename(label: u8[:]) -> u8[>..] {
    var dot = label.len;
    while dot > 0 && label[dot - 1] != '.' { dot--; }
    if dot == 0 { return str(label, " - review"); }
    return str(label[..dot - 1], " - review", label[dot - 1..]);
}

fn lua_quote(s: u8[:]) -> u8[>..] {
    var out = str("'");
    for c in s {
        if c == '\n' { out.append("\\n"); }
        else if c == '\r' { out.append("\\r"); }
        else { if c == 39 || c == 92 { out.push(92); } out.push(c); }
    }
    out.push(39);
    return out;
}
fn lua_key(s: u8[:]) -> u8[>..] {
    var bare = s.len > 0 && !digit(s[0]);
    for c in s { if !digit(c) && !(c >= 'A' && c <= 'Z') && !(c >= 'a' && c <= 'z') && c != '_' { bare = false; } }
    for k in split("and break do else elseif end false for function goto if in local nil not or repeat return then true until while", ' ') { if k == s { bare = false; } }
    if bare { return str(s); }
    return str("[", lua_quote(s), "]");
}
fn tag_module(t: game::Table&, gem: bool, out: Drafts&) {
    var tags = str(if gem { "local data = {}\ndata.tags = {\n" } else { "local data = {\n" });
    var lookup = str("}\ndata.lookup = {\n");
    var strings: u8[>..] = [];
    var seen = dictionary<const u8[:], bool> {};
    let id_col = t.column("Id");
    let name_col = t.column(if gem { "Name" } else { "DisplayString" });
    for i in t.count {
        let id = field_text(t, i, id_col);
        let raw = field_text(t, i, name_col);
        var label: const u8[:] = raw[..];
        if gem && starts_with(raw, "[") && ends_with(raw, "]") {
            let parts = split(raw[1..raw.len - 1], '|');
            label = parts[parts.len - 1];
        }
        for part in (if gem { 2 } else { 1 }) {
            let key = if part == 0 { str("id:", id) } else { str("tag:", label) };
            if key == "tag:" { continue; }
            let start = strings.len;
            strings.append(key);
            let stored = strings[start..];
            if seen.contains(stored) { fail(str("Duplicate gem tag: ", key)); }
            seen.insert(stored, true);
        }
        if !gem {
            format(tags, "\t", lua_key(id), " = {");
            if label.len > 0 { format(tags, "\n\t\tname = ", lua_quote(label), ",\n\t"); }
            tags.append("},\n");
            continue;
        }
        format(tags, "\t", lua_key(id), " = {\n\t\tid = ", i + 1, ",\n\t\ttag = ", lua_quote(label), ",\n\t},\n");
        if label.len > 0 { format(lookup, "\t", lua_key(label), " = ", lua_quote(id), ",\n"); }
    }
    if gem { tags.append(lookup); }
    tags.append("}\nreturn data");
    page(out, if gem { "lua_module_gem_tags.lua" } else { "lua_module_tags.lua" }, tags);
}

fn ascendancies(t: game::Table&, r: WikiRequest&, patch: u8[:], lua: bool, out: Drafts&) {
    let by_id = r.ids.len > 0;
    let terms = if by_id { r.ids } else { r.names };
    let id_col = t.column("Id");
    let name_col = t.column("Name");
    let text_col = t.column("FlavourText");
    let disabled = t.column("Disabled");
    var missing: u8[>..] = [];
    for n in max(1, terms.len) {
        let before = out.pages.len;
        for i in t.count {
            if linked(t, i, disabled) == 1 { continue; }
            let id = field_text(t, i, id_col);
            let name = field_text(t, i, name_col);
            if !r.every && terms[n] != (if by_id { id[..] } else { name[..] }) { continue; }
            let raw = field_text(t, i, text_col);
            if id.len == 0 || name.len == 0 || trim(raw).len == 0 || find(name, "[DNT") >= 0 { continue; }
            let title = if game::at_least(patch, "1.0") { name[..] } else { id[..] };
            var flavour = str("''");
            for line, j in split(trim(raw), '\n') { if j > 0 { flavour.append("<br>"); } flavour.append(trim(line)); }
            flavour.append("''");
            var body: u8[>..] = [];
            if lua {
                body.append("return {\n");
                lua_field(body, "name", title);
                lua_field(body, "flavour_text", flavour);
                body.push('}');
            } else { format(body, "{{Ascendancy class\n|name = ", title, "\n|flavour_text = ", flavour, "\n}}"); }
            page(out, str("ascendancy_", filename(id), if lua { ".lua" } else { ".txt" }), body);
        }
        if !r.every && before == out.pages.len { format(missing, " ", terms[n]); }
    }
    if missing.len > 0 { fail(str("Unknown ascendancy:", missing)); }
}

fn wiki_export(options: Selection&, r: WikiRequest&, target: u8[:], folder: bool, quiet: bool, lua: bool, m: MapOptions, rows: RowOptions = RowOptions {}) {
    let module = r.topic == "module";
    if module && r.names.len != 1 { fail("Expected one Lua module name."); }
    if r.topic == "ascendancy" && r.game_id != 2 { fail("This draft requires the Python CLI."); }
    if r.topic == "mod" { check_rows(r, rows); }
    else if r.topic == "area" { validate_selection(r, rows, r.filter.len > 0, r.filter.len > 0); }
    else if r.topic == "mastery" { validate_selection(r, rows, false, r.filter.len > 0); }
    else if r.topic == "item" { validate_selection(r, rows, r.classes.len + r.class_ids.len + r.filter.len > 0, false); }
    else if r.topic == "ascendancy" { validate_selection(r, rows, false, false); }
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.language.len == 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    let root = table_root(r.game_id, options, config);
    let build = table_build(root, options.patch);
    let language = language_name(if options.language.len > 0 { options.language } else { setting(config, "language") });
    var out = Drafts { [], [] };
    var art = Drafts { [], [] };
    var no_maps: MapItem[>..] = [];
    if r.topic == "mod" { mod_export(root, build, language, r, rows, lua, out); }
    else if r.topic == "area" { area_export(root, build, language, r, rows, lua, out, quiet, options.debug); }
    else if r.topic == "mastery" { mastery_export(root, build, language, r, rows, lua, out, art, m.images.len > 0, quiet); }
    else if r.topic == "map" { if r.game_id != 1 { usage("map export", "Maps require --game 1"); } map_export(root, build, language, r, m, lua, out, art); }
    else if module && r.names[0] == "ot" { object_stats(root, r.game_id == 1, language, out); }
    else if module && (r.names[0] == "minimap" || r.names[0] == "monster" || (r.names[0] == "bestiary" && r.game_id == 1)) { joined_module(root, build, language, r.game_id, r.names[0], out); }
    else if module && (r.game_id != 2 || (r.names[0] != "tags" && r.names[0] != "gemtags")) { fail("Unsupported Lua module."); }
    else if r.topic == "item" { equipment(root, build, language, r, lua, out, no_maps[..], m.images.len > 0, art); } else {
        let table = if !module { "Ascendancy" } else if r.names[0] == "tags" { "Tags" } else { "GemTags" };
        var paths: u8[][>..] = [];
        if language != "English" { paths.push(str("Data/Balance/", language, "/", table, ".datc64")); }
        paths.push(str("Data/Balance/", table, ".datc64"));
        var index = storage::Index {};
        if !storage::index_data(root, paths[..], index) { fail("Could not read the bundle index."); }
        let src = Source { root, build, language, index };
        let raw = table_bytes(src, table);
        let cols = game::schema(2, build, table);
        let t = opened(raw, cols, table);
        if module { tag_module(t, table == "GemTags", out); } else { ascendancies(t, r, build, lua, out); }
    }
    if out.pages.len == 0 { fail("No matching drafts."); }
    let held = report_reviews(out, options.debug);
    if (module || lua) && !folder && out.pages.len > 1 { fail("This export produces multiple Lua modules. Use --output-dir DIR."); }
    if folder || target != "-" { check_output(target); }
    let images = local_path(m.images);
    if art.pages.len > 0 {
        if (folder || target != "-") && (images == target || starts_with(images, str(target, "/")) || starts_with(target, str(images, "/"))) { fail("Choose separate draft and image destinations."); }
        check_output(images);
    }
    publish(out.pages[..], target, folder, quiet) { p, label, draft =>
        if p.hold.len > 0 { label.append(review_filename(p.label)); } else { label.append(p.label); }
        draft.append(p.body);
    };
    if art.pages.len > 0 { publish(art.pages[..], images, true, quiet) { p, label, draft => label.append(p.label); draft.append(p.body); }; }
    if folder && !quiet && held > 0 { write_stderr(str("Check the ", count_text(held), " files marked 'review' for incomplete data.\n")); }
}

fn gem_export(options: Selection&, query: u8[:], effect: u8[:], target: u8[:], quiet: bool) {
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.language.len == 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    let root = table_root(2, options, config);
    var digest: u8[>..] = [];
    let build = pinned_build(root, options.patch, digest);
    let language = language_name(if options.language.len > 0 { options.language } else { setting(config, "language") });
    var d = GemData { root, build, language };
    var err:     u8[>..]        = [];
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    if !gem_catalogue(d, err) || !select_gems(d, query, effect, choices, skipped, err) { fail(err); }
    if target != "-" { check_output(target); }
    var index = SkillIndex {};
    var files = storage::Index {};
    var book = game::Descriptions {};
    var links = game::Links {};
    let resources = GemResources { index, files, book, links };
    if !prepare_gems(d, choices, resources, err) { fail(err); }
    let data = skill_data(d, index);
    var drafts = Drafts { [], [] };
    var seen = dictionary<const u8[:], bool> {};
    if options.debug && !quiet {
        let base = gem_table(d, "BaseItemTypes");
        write_stderr(str("Processing item with rowid ", choices[0].base, ": ", gem_text(base, choices[0].base, "Name"), "\n"));
    }
    for choice in choices {
        var levels = GemLevels {};
        var page = SkillPage {};
        var audit = GemAudit {};
        if !project_gem(data, choice, resources, page, levels, audit) { fail(page.error); }
        if !quiet { for warning in page.warnings { write_stderr(str("Warning: ", warning, "\n")); } }
        let fields = page.fields[..];
        let variant = gem_value(fields, "gem_effect_id");
        let label = str(gem_value(fields, "name"), " (", if variant.len > 0 { variant } else { gem_value(fields, "metadata_id") }, ")");
        if audit.failed { fail(str(label, ": ", audit.reasons)); }
        if seen.contains(variant) { fail(str("Unexpected or duplicate gem variant ", gem_repr(variant))); }
        seen.insert(retain(drafts.text, variant), true);
        page_review(drafts, "gem", gem_format_fields(fields), audit.reasons, label);
    }
    report_reviews(drafts, true);
    publish(drafts.pages[..], target, false, quiet) { p, label, draft => draft.append(p.body); };
}

fn wiki_tables(root: u8[:], build: u8[:], lang: u8[:], id: i64, tables, required: i64, data: u8[>..]&, fields: game::Column[>..]&, loaded: game::Table[>..]&) {
    var paths: u8[][>..] = [];
    for table in tables { paths.push(item_path(id, lang, table)); }
    if lang != "English" { for table in tables { paths.push(item_path(id, "English", table)); } }
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index, tables.len) { fail("Cannot read wiki index."); }
    for table, j in tables {
        let start = fields.len;
        fields.append(game::schema(id, build, table));
        let cols = fields[start..];
        var raw: u8[>..] = [];
        var present = false;
        var ok = storage::load_checked(root, item_path(id, lang, table), index, raw, present);
        if !ok && !present && lang != "English" { ok = storage::load_checked(root, item_path(id, "English", table), index, raw, present); }
        if !ok && (present || j < required) { fail(str("Cannot read ", table)); }
        if !ok { loaded.push(game::Table { "", cols, 8, 0, 0, 0 }); continue; }
        loaded.push(opened(retain(data, raw), cols, table));
    }
}
