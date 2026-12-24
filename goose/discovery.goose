import gems from "./gems";
import regex;
import dictionary;
import os;
import std;

struct Source { root: const u8[:], patch: const u8[:], language: const u8[:], index: storage::Index& }

fn table_bytes(src: Source&, name: u8[:], optional: bool = false) -> u8[>..] {
    var bytes: u8[>..] = [];
    if src.language.len > 0 && src.language != "English" {
        let local = str("Data/Balance/", src.language, "/", name, ".datc64");
        if storage::load(src.root, local, src.index, bytes) { return bytes; }
        if bytes.len > 0 { fail(str("Incomplete localized table: ", name)); }
    }
    if !storage::load(src.root, str("Data/Balance/", name, ".datc64"), src.index, bytes) && (!optional || bytes.len > 0) {
        fail(str("Cannot read ", name, " from ", src.root));
    }
    return bytes;
}

fn opened(data: u8[:], columns: game::Column[:], name: u8[:]) -> game::Table {
    let t = game::open_dat(data, columns, 8);
    if t.width == 0 { fail(str("Unexpected DAT layout for ", name, ". Check --patch and the local game files.")); }
    return t;
}

fn field_text(t: game::Table&, i: i64, col: game::Column) -> u8[>..] {
    let text, ok = t.text(i, col);
    if !ok { fail(str("Invalid ", col.name, " reference in row ", i, ".")); }
    return text;
}

fn linked(t: game::Table&, i: i64, col: game::Column) -> i64 {
    let link = t.cells(i, col);
    if link.missing(0) { return -1; }
    return link.integer(0);
}

fn selectable(src: Source&, count: i64, gem: bool, aliases: Found[>..]&, names: u8[>..]&) -> bool[>..] {
    var available: bool[>..] = [];
    for i in count { available.push(false); }
    let table = if gem { "SkillGems" } else { "QuestItems" };
    let raw = table_bytes(src, table, !gem);
    if raw.len == 0 { return available; }
    let columns = game::schema(2, src.patch, table);
    let rows = opened(raw, columns, table);
    if rows.count == 0 { return available; }
    let base_type = rows.column("BaseItemType");
    let variants_col = rows.column("GemEffects");
    let vaal = rows.column("IsVaalVariant");
    if !gem {
        for i in rows.count {
            let item = linked(rows, i, base_type);
            if item >= 0 && item < count { available[item] = true; }
        }
        return available;
    }
    let effects_raw = table_bytes(src, "GemEffects");
    let fields = game::schema(2, src.patch, "GemEffects");
    let effects = opened(effects_raw, fields, "GemEffects");
    let granted = effects.column("GrantedEffect");
    let color = effects.column("ItemColor");
    let effect_name = effects.column("Name");
    for i in rows.count {
        let item = linked(rows, i, base_type);
        if item < 0 || item >= count { continue; }
        let variants, ok = rows.list(i, variants_col);
        if !ok { fail("Invalid gem effects list."); }
        for j in variants.count {
            let v = variants.integer(j);
            if v < 0 || v >= effects.count || linked(effects, v, granted) < 0 { continue; }
            if linked(rows, i, vaal) == 1 && linked(effects, v, color) != 3 { continue; }
            let raw_name = field_text(effects, v, effect_name);
            if find(raw_name, "[DNT") >= 0 { continue; }
            available[item] = true;
            if raw_name.len > 0 {
                let start = names.len;
                names.append(raw_name);
                aliases.push(Found { item, names[start..] });
            }
        }
    }
    return available;
}

fn id_label(id: u8[:]) -> u8[>..] {
    let parts = split(id, '/');
    let stem = parts[parts.len - 1];
    var label: u8[>..] = [];
    for c, i in stem {
        if i > 0 && stem[i - 1] >= 'a' && stem[i - 1] <= 'z' && ((c >= 'A' && c <= 'Z') || digit(c)) { label.push(' '); }
        label.push(if c == '_' { ' ' } else { c });
    }
    return label;
}

fn hidden_tag(src: Source&) -> i64 {
    let raw = table_bytes(src, "Tags", true);
    if raw.len == 0 { return -1; }
    let cols = game::schema(2, src.patch, "Tags");
    let tags = opened(raw, cols, "Tags");
    let tag_id = tags.column("Id");
    for i in tags.count { if field_text(tags, i, tag_id) == "demigods" { return i; } }
    return -1;
}

struct Found { row: i64, name: const u8[:] }

fn exclusions(excluded: dictionary<const u8[:], bool>&, compiled: regex::Regex[>..]&, patterns: dictionary<const u8[:], regex::Regex?>&, gem: bool, first: bool = false) {
    let rules = if first { embed_file("data/poe1-excluded.tsv") } else { embed_file("data/item-rules.tsv") };
    for line in split(rules, '\n') {
        let rule, rest, ok = split_once(line, '\t');
        if rule == "pattern" {
            let cls, value, found = split_once(rest, '\t');
            if gem { continue; }
            patterns.insert(cls, compiled.push(regex::compile(value)));
        } else if rule == "class" || rule == "id" { excluded.insert(rest, true); }
    }
}
fn excluded_item(kind: u8[:], id: u8[:], equipment: bool, excluded: dictionary<const u8[:], bool>&, patterns: dictionary<const u8[:], regex::Regex?>&) -> bool {
    if excluded.contains(kind) || ends_with(kind, "_OLD") || excluded.contains(id) { return true; }
    if equipment && find(id, "Verisium") >= 0 && id != "Metadata/Items/Armours/BodyArmours/FourBodyStrDexInt3Verisium9" { return true; }
    let pattern = patterns.get(kind);
    return pattern && regex::matches(pattern, folded(id));
}

extern fn local_label(text: const u8[:]) -> i32;

fn catalogue(src: Source&, base: game::Table&, classes: game::Table&, gem: bool, names: u8[>..]&, choices: Choice[>..]&, base_targets: bool = false) {
    var aliases: Found[>..] = [];
    let available = selectable(src, base.count, gem, aliases, names);
    var effects = game::RowLinks {};
    if gem {
        effects.init(base.count, aliases.len);
        for term, i in aliases { effects.add(term.row, i); }
    }
    let hidden = if gem { -1 } else { hidden_tag(src) };
    var titles = dictionary<const u8[:], const u8[:]> {};
    let language = if src.language.len == 0 || src.language == "English" { "english" } else { "local" };
    var excluded = dictionary<const u8[:], bool> {};
    var compiled: regex::Regex[>..] = [];
    var patterns = dictionary<const u8[:], regex::Regex?> {};
    var gem_classes = dictionary<const u8[:], bool> {};
    exclusions(excluded, compiled, patterns, gem);
    for line in split(embed_file("data/item-rules.tsv"), '\n') {
        let rule, rest, ok = split_once(line, '\t');
        if rule == "english" || rule == "local" {
            let id, suffix, valid = split_once(rest, '\t');
            if rule == language { titles.insert(id, suffix); }
        } else if rule == "gem" { gem_classes.insert(rest, false); }
        else if rule == "uncut" { gem_classes.update(rest, true) { it = true; }; }
    }
    var counts = dictionary<const u8[:], i64> {};
    var items: Found[>..] = [];
    let item_class = base.column("ItemClass");
    let base_id = base.column("Id");
    let domain = base.column("ModDomain");
    let base_tags = base.column("Tags");
    let base_name = base.column("Name");
    let drop_level = base.column("DropLevel");
    let class_key = classes.column("Id");
    var keys: const u8[:][>..] = [];
    fn offer(i: i64, text: u8[:], start: i64) {
        if local_label(text) == 0 { fail("A local item or gem name is blank or contains unsafe characters.\nCheck the selected game files, patch and language."); }
        let from = names.len;
        if gem { names.append(gem_name(text)); }
        else { names.append(trim(text)); }
        let stored = names[from..];
        let key_start = names.len;
        if gem { names.append(folded(stored)); }
        let key = if gem { names[key_start..] } else { stored };
        if contains(keys[start..], key) { return; }
        keys.push(key);
        counts.update(key, 0) { it += 1; };
        items.push(Found { i, stored });
    }
    // Resolve only referenced classes: unused malformed rows must not fail the catalogue.
    var class_names: const u8[:][>..] = [];
    class_names.resize(classes.count, "");
    for i in base.count {
        let class_id = linked(base, i, item_class);
        if class_id < 0 || class_id >= classes.count { continue; }
        if class_names[class_id].len == 0 {
            let start = names.len;
            names.append(field_text(classes, class_id, class_key));
            class_names[class_id] = names[start..];
        }
        let kind = class_names[class_id];
        if gem {
            let uncut = gem_classes.get(kind);
            guard uncut else { continue; }
            if !uncut && !available[i] { continue; }
        } else {
            if kind == "QuestItem" && !available[i] { continue; }
            let id = field_text(base, i, base_id);
            let equipment = linked(base, i, domain) == 1;
            if excluded_item(kind, id, equipment, excluded, patterns) { continue; }
            if hidden >= 0 && equipment {
                let tags, ok = base.list(i, base_tags);
                if !ok { fail("Invalid item tag list."); }
                var hide = false;
                for j in tags.count { if tags.integer(j) == hidden { hide = true; break; } }
                if hide { continue; }
            }
        }
        let text = field_text(base, i, base_name);
        if text.len == 0 || find(text, "[DNT") >= 0 || find(text, "[UNUSED") >= 0 { continue; }
        let start = items.len;
        offer(i, text, start);
        if gem { effects.rows(i) { j => offer(i, aliases[j].name, start); }; }
    }
    var seen = dictionary<const u8[:], bool> {};
    for item, j in items {
        let count = counts.get(keys[j]);
        guard count else { continue; }
        let from = names.len;
        names.append(item.name);
        if count > 1 && !gem {
            let id = field_text(base, item.row, base_id);
            let title = titles.get(id);
            let cls = linked(base, item.row, item_class);
            let level = linked(base, item.row, drop_level);
            if title { names.append(title); }
            else {
                let kind = class_names[cls];
                var unique_class = true;
                var unique_level = true;
                for other in items {
                    if other.row == item.row || other.name != item.name { continue; }
                    if linked(base, other.row, item_class) == cls { unique_class = false; }
                    if linked(base, other.row, drop_level) == level { unique_level = false; }
                }
                if unique_class && kind == "QuestItem" { names.append(" (Quest Item)"); }
                else if unique_level { format(names, " (drop level ", level, ")"); }
                else { format(names, " (", id_label(if unique_class { kind } else { id }), ")"); }
            }
        } else if count > 1 {
            let label = id_label(field_text(base, item.row, base_id));
            var suffix = label[..];
            if label.len > item.name.len && ends_with(folded(label), str(" ", folded(item.name))) { suffix = suffix[..suffix.len - item.name.len - 1]; }
            if starts_with(suffix, "Skill Gem ") { suffix = suffix[10..]; }
            format(names, " (", suffix, ")");
        }
        let name = names[from..];
        let begin = names.len;
        names.append(folded(name));
        let key = names[begin..];
        if seen.insert(key, true) { choices.push(Choice { name, if base_targets { item.row } else { choices.len }, key }); }
    }
}

struct Selection { root: const u8[:], language: const u8[:], patch: const u8[:], config: const u8[:], debug: bool = false }

fn quoted(value: u8[:]) -> u8[>..] {
    var out = str("'");
    format_replaced(out, value, "'", "'\"'\"'");
    out.push(39);
    return out;
}

fn discover(options: Selection&, resource: u8[:], query: u8[:], interactive: bool, offline: bool = false) -> bool {
    let root = options.root;
    let requested = options.patch;
    let language = options.language;
    let profile = options.config;
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.language.len == 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    let saved = setting(config, "language");
    let locale = language_name(if language.len == 0 { saved } else { language });
    var folder = source_folder(root, config, requested, interactive);
    let preferred = setting(config, "build2");
    let build = if requested.len > 0 { requested } else if build_number(preferred) { preferred } else { embed_file("data/default-build") };
    let cached = str(default_cache(2), "/", build);
    if interactive && root.len == 0 && (folder.len == 0 || (folder == cached && needs_download(folder))) {
        write_stderr("No local PoE 2 data found. ");
        if offline { write_stderr("Downloading is disabled by --offline.\n"); return false; }
        let answer = folded(ask(str("Download game data now for ", build, "? [y/N]")));
        if answer != "yes" && answer != "y" { write_stderr("Download skipped.\n"); return false; }
        var request = CacheRequest { 2, build };
        download_build(cached, request, false, false);
        folder = str(cached);
    }
    if folder.len == 0 { return false; }
    let parts = split(folder, '/');
    let hint = if requested.len == 0 { parts[parts.len - 1] } else { requested };
    if interactive && resource == "gem" && !build_number(hint) { fail("Unknown PoE 2 build. Use --patch BUILD to select the data version."); }
    var paths: u8[][>..] = [];
    for table in ["ItemClasses", "BaseItemTypes", "SkillGems", "GemEffects", "QuestItems", "Tags"] {
        if resource == "gem" && (table == "QuestItems" || table == "Tags") { continue; }
        if resource != "gem" && (table == "SkillGems" || table == "GemEffects") { continue; }
        if locale.len > 0 && locale != "English" { paths.push(str("Data/Balance/", locale, "/", table, ".datc64")); }
        paths.push(str("Data/Balance/", table, ".datc64"));
    }
    var index = storage::Index {};
    if !storage::index_data(folder, paths[..], index) { fail("Could not read the bundle index."); }
    let client = Source { folder, hint, locale, index };
    let class_data = table_bytes(client, "ItemClasses");
    let base_data = table_bytes(client, "BaseItemTypes");
    let patch = if build_number(hint) { hint } else { game::detect_build(class_data, base_data) };
    let src = Source { folder, patch, locale, index };
    let class_fields = game::schema(2, patch, "ItemClasses");
    let classes = opened(class_data, class_fields, "ItemClasses");
    let base_fields = game::schema(2, patch, "BaseItemTypes");
    let base = opened(base_data, base_fields, "BaseItemTypes");
    var names:   u8[>..]     = [];
    var choices: Choice[>..] = [];
    catalogue(src, base, classes, resource == "gem", names, choices);
    if choices.len == 0 { fail(str("No ", resource, " names available.")); }
    if interactive {
        let example = if resource == "gem" { "Ice Nova" } else { "Crude Bow" };
        let index = pick(choices, choices.len, query, example, resource);
        if index < 0 { return false; }
        let name = choices[index].name;
        let selected = Selection { folder, locale, patch, profile, options.debug };
        let done = destination(name, resource) { path =>
            if resource == "gem" {
                var gem = GemArguments { GemSelector.Name { name } };
                gem_command(selected, gem, "gem export", path, false, true);
            } else {
                let terms: const u8[:][]    = [name];
                let none:  const u8[:][>..] = [];
                let req = WikiRequest { "item", 2, terms[..], none[..], none[..], none[..], "", false };
                wiki_export(selected, req, path, false, true, false, MapOptions {});
            }
        };
        return done;
    }
    let hits = search(choices, choices.len, query);
    for hit in hits { print(choices[hit.index].name); }
    return true;
}
