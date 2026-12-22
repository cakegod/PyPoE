// PoE 2 gem selection and uncut gem export. Skill gem projections are not
// native yet; this module matches Python for selection errors and uncut pages.
import std;
import .progression;
import dictionary;
import game from "../game";
import storage from "../storage";

extern fn gem_fold_point(cp: i32, mode: i32, out: i32[:]) -> i64;

fn gem_is_digit(c: u8) -> bool { return c >= '0' && c <= '9'; }

// ICU case folding copied from names.goose under this package's own C symbol.
fn gem_fold(s: u8[:], mode: i32 = 0) -> u8[>..] {
    var out: u8[>..] = [];
    each_utf8(s) { cp =>
        if cp < 128 {
            let c = (if cp >= 'A' && cp <= 'Z' { cp + 32 } else { cp }) as u8;
            if mode != 2 || gem_is_digit(c) || (c >= 'a' && c <= 'z') { out.push(c); }
        } else {
            var points: i32[64] = [0; 64];
            let count = gem_fold_point(cp as i32, mode, points);
            if count < 0 { abort("Unicode normalization failed."); }
            for i in count { push_utf8(out, points[i]); }
        }
    };
    return out;
}

fn gem_keep(store: u8[>..]&, text: u8[:]) -> const u8[:] {
    let start = store.len;
    store.append(text);
    return store[start..];
}

fn gem_comma(out: u8[>..]&, value: u8[:]) {
    if value.len == 0 { return; }
    if out.len > 0 { out.append(", "); }
    out.append(value);
}

fn gem_comma_unique(out: u8[>..]&, value: u8[:]) {
    if value.len == 0 { return; }
    for part in split(out, ", ") { if part == value { return; } }
    gem_comma(out, value);
}

fn gem_rstrip(text: u8[:]) -> const u8[:] {
    var end = text.len;
    while end > 0 && contains(" \t\n\r\x0b\x0c", text[end - 1]) { end--; }
    return text[..end];
}

// A bound monster fills the suffix at runtime. An unbound gem has no such name.
fn gem_name(raw: u8[:]) -> u8[>..] {
    let trimmed = gem_rstrip(raw);
    let suffix = ": {0}";
    if ends_with(trimmed, suffix) { return str(trimmed[..trimmed.len - suffix.len]); }
    return str(trimmed);
}

fn gem_id_words(identifier: u8[:]) -> u8[>..] {
    var start = 0;
    for c, i in identifier { if c == '/' { start = i + 1; } }
    let stem = identifier[start..];
    var out: u8[>..] = [];
    for c, i in stem {
        if i > 0 && stem[i - 1] >= 'a' && stem[i - 1] <= 'z' && ((c >= 'A' && c <= 'Z') || gem_is_digit(c)) { out.push(' '); }
        out.push(if c == '_' { ' ' } else { c });
    }
    return out;
}

fn gem_qualified(name: u8[:], base_id: u8[:]) -> u8[>..] {
    let words = gem_id_words(base_id);
    let folded_words = gem_fold(words, 0);
    let folded_name = gem_fold(name, 0);
    var rest: u8[>..] = [];
    if ends_with(folded_words, str(" ", folded_name)) && words.len >= name.len + 1 {
        rest.append(words[..words.len - name.len - 1]);
    } else { rest.append(words); }
    let prefix = "Skill Gem ";
    if starts_with(rest, prefix) { return str(name, " (", rest[prefix.len..], ")"); }
    return str(name, " (", rest, ")");
}

fn gem_name_matches(query_folded: u8[:], name: u8[:], base_id: u8[:]) -> bool {
    let folded = gem_fold(name, 0);
    if query_folded == folded { return true; }
    if starts_with(query_folded, str(folded, " (")) {
        return query_folded == gem_fold(gem_qualified(name, base_id), 0);
    }
    return false;
}

fn gem_repr(s: u8[:]) -> u8[>..] {
    let has_single = contains(s, '\'');
    let has_double = contains(s, '"');
    let quote: u8 = if has_single && !has_double { '"' } else { '\'' };
    var out: u8[>..] = [];
    out.push(quote);
    let hex = "0123456789abcdef";
    for c in s {
        if c == quote || c == '\\' { out.push('\\'); out.push(c); }
        else if c == '\n' { out.append("\\n"); }
        else if c == '\r' { out.append("\\r"); }
        else if c == '\t' { out.append("\\t"); }
        else if c < 32 || c == 127 { out.append("\\x"); out.push(hex[c / 16]); out.push(hex[c % 16]); }
        else { out.push(c); }
    }
    out.push(quote);
    return out;
}

struct GemSpan { a: const u8[:], b: const u8[:] }

fn gem_similarity(a: u8[:], b: u8[:]) -> f64 {
    if a.len + b.len == 0 { return 1.0; }
    var total = a.len + b.len;
    var pending: GemSpan[>..<] = [];
    pending.push(GemSpan { a, b });
    var matched = 0;
    while pending.len > 0 {
        let part = pending.pop();
        var longest = 0;
        var x = 0;
        var y = 0;
        for i in part.a.len {
            for j in part.b.len {
                var n = 0;
                while i + n < part.a.len && j + n < part.b.len && part.a[i + n] == part.b[j + n] { n++; }
                if n > longest { longest = n; x = i; y = j; }
            }
        }
        if longest == 0 { continue; }
        matched += longest;
        if x > 0 && y > 0 { pending.push(GemSpan { part.a[..x], part.b[..y] }); }
        if x + longest < part.a.len && y + longest < part.b.len { pending.push(GemSpan { part.a[x + longest..], part.b[y + longest..] }); }
    }
    return (2 * matched) as f64 / total;
}

fn gem_suggestion(names: const u8[:][:], query: u8[:]) -> u8[>..] {
    var sorted: const u8[:][>..] = [];
    for n in names { sorted.push(n); }
    sort(sorted) { a, b => compare(a, b) < 0 };
    var folded_store: u8[>..] = [];
    var canonical = dictionary<const u8[:], const u8[:]> {};
    for n in sorted {
        let key = gem_keep(folded_store, gem_fold(n, 0));
        let _ = canonical.insert(key, n);
    }
    let qfold = gem_fold(query, 0);
    var keys:   const u8[:][>..] = [];
    var values: const u8[:][>..] = [];
    canonical.each() { key, value => keys.push(key); values.push(value); };
    var best_score = 0.67;
    var best_i = -1;
    for key, i in keys {
        let low = min(key.len, qfold.len);
        if (key.len + qfold.len) > 0 && ((2 * low) as f64) / (key.len + qfold.len) >= 0.67 {
            let score = gem_similarity(qfold, key);
            if score >= 0.67 && (score > best_score || (score == best_score && (best_i < 0 || compare(key, keys[best_i]) > 0))) {
                best_score = score; best_i = i;
            }
        }
    }
    if best_i >= 0 { return str(" Did you mean ", values[best_i], "?"); }
    return str("");
}

fn gem_candidate(lang: u8[:], name: u8[:], root_index: i64, suffix: u8[:]) -> u8[>..] {
    if lang == "English" {
        return str(if root_index == 0 { "Data/Balance/" } else { "Data/" }, name, suffix);
    }
    if root_index == 0 { return str("Data/Balance/", lang, "/", name, suffix); }
    if root_index == 1 { return str("Data/", lang, "/", name, suffix); }
    if root_index == 2 { return str("Data/Balance/", name, suffix); }
    return str("Data/", name, suffix);
}

fn gem_root_count(lang: u8[:]) -> i64 { return if lang == "English" { 2 } else { 4 }; }

root struct GemData {
    root:   const u8[:],
    build:  const u8[:],
    lang:   const u8[:],
    bytes:  u8[][>..]                            = [],
    fields: game::Column[>..]                    = [],
    tables: dictionary<const u8[:], game::Table> = dictionary<const u8[:], game::Table> {},
}

fn gem_table_file(root: u8[:], candidates: const u8[:][:], index: storage::Index&, step: i64, found: bool&, bad: bool&) -> u8[>..] {
    var raw: u8[>..] = [];
    var i = 0;
    while i < candidates.len {
        var present = false;
        if storage::load_checked(root, candidates[i], index, raw, present) { found = true; break; }
        if present { bad = true; break; }
        i += step;
    }
    return raw;
}

fn gem_load_tables(d: GemData&, names: const u8[:][:], required: i64, err: u8[>..]&) -> bool {
    var paths:      u8[][>..]        = [];
    var candidates: const u8[:][>..] = [];
    let roots = gem_root_count(d.lang);
    for r in roots {
        for suffix in [".datc64", ".dat64", ".dat"] {
            for name in names { candidates.push(paths.push(gem_candidate(d.lang, name, r, suffix))[..]); }
        }
    }
    var index = storage::Index {};
    if !storage::index_data(d.root, candidates, index, names.len) { err.append("Cannot read gem index."); return false; }
    var layouts = dictionary<const u8[:], const u8[:]> {};
    game::each_layout(2, d.build) { name, description => layouts.insert(name, description); };
    for name, ni in names {
        let cstart = d.fields.len;
        let layout = layouts.get(name);
        if layout { d.fields.append(game::layout(layout, 8)); }
        let cols = d.fields[cstart..];
        var found = false;
        var bad = false;
        let raw .= d.bytes.push(gem_table_file(d.root, candidates[ni..], index, names.len, found, bad));
        if !found {
            if bad || ni < required { format(err, "Cannot read ", name); return false; }
            d.tables.insert(name, game::Table { "", cols, 8, 0, 0, 0 });
            continue;
        }
        let t = game::open_dat(raw, cols, 8);
        if t.width == 0 {
            format(err, "Unexpected DAT layout for ", name, ". Check --patch and the local game files.");
            return false;
        }
        d.tables.insert(name, t);
    }
    return true;
}

fn gem_table(d: GemData&, name: u8[:]) -> game::Table {
    let found = d.tables.get(name);
    if found { return found; }
    return game::Table { "", d.fields[..0], 8, 0, 0, 0 };
}

fn gem_text(t: game::Table&, row: i64, name: u8[:]) -> u8[>..] {
    let c = t.column(name);
    let text, ok = t.text(row, c);
    if !ok { return str(""); }
    return text;
}

fn gem_int(t: game::Table&, row: i64, name: u8[:]) -> i64 {
    let c = t.column(name);
    let cell = t.cells(row, c);
    if cell.count == 0 || cell.missing(0) { return 0; }
    return cell.integer(0);
}

fn gem_ref(t: game::Table&, row: i64, name: u8[:]) -> i64 {
    let c = t.column(name);
    let cell = t.cells(row, c);
    if cell.count == 0 || cell.missing(0) { return -1; }
    return cell.integer(0);
}

fn gem_list(t: game::Table&, row: i64, name: u8[:]) -> game::Cells, bool {
    return t.list(row, t.column(name));
}

fn gem_client_string(d: GemData&, key: u8[:], out: u8[>..]&) -> bool {
    let cs = gem_table(d, "ClientStrings");
    let id_col = cs.column("Id");
    let text_col = cs.column("Text");
    for i in cs.count {
        let id, ok = cs.text(i, id_col);
        if !ok || id != key { continue; }
        let value, good = cs.text(i, text_col);
        if !good { return false; }
        out.append(value);
        return true;
    }
    return false;
}

// Index the selected definitions with their common parents. Custom parents
// outside the request set still resolve through the client index.
fn gem_paths(paths: u8[][>..]&, base: game::Table&, row: i64) {
    for key in ["Id", "InheritsFrom"] {
        let path = gem_text(base, row, key);
        if path.len > 0 { paths.push(str(path, ".it")); }
    }
}

fn gem_parents(paths: u8[][>..]&) {
    paths.push(str("Metadata/Items/Item.it"));
    paths.push(str("Metadata/Items/Gems/AbstractSkillGem.it"));
}

fn gem_it_chain(root: u8[:], index: storage::Index&, start: u8[:], tags: u8[>..]&, help: u8[>..]&, required: bool, err: u8[>..]&) -> bool {
    var current = str(start);
    for depth in 32 {
        if current.len == 0 || current == "nothing" { return true; }
        if !storage::safe(current) { err.append(str("Invalid item definition path: ", current)); return false; }
        let path = str(current, ".it");
        var raw: u8[>..] = [];
        var present = false;
        var found = storage::load_checked(root, path, index, raw, present);
        if !found && !present && index.seed != 0 && !index.entries.contains(storage::key(path, index.seed)) {
            var extra = storage::Index {};
            if !storage::index_data(root, [path[..]], extra) { err.append("Cannot read gem index."); return false; }
            found = storage::load_checked(root, path, extra, raw, present);
        }
        if !found {
            if present || (depth == 0 && required) { format(err, "Cannot read ", path); return false; }
            return true;
        }
        let text, ok = game::stat_text(raw);
        if !ok { format(err, "Invalid item definition: ", path); return false; }
        current.clear();
        for line in split(text, '\n') {
            if trim(line) == "client" { break; }
            let key, tail, has_value = split_once(line, '"');
            if !has_value { continue; }
            let value, rest, closed = split_once(tail, '"');
            if !closed { continue; }
            if trim(key) == "extends" { current.append(value); }
            if trim(key) == "tag =" { gem_comma_unique(tags, value); }
            if trim(key) == "description_text =" && help.len == 0 { help.append(value); }
        }
    }
    err.append("Item definition inheritance cycle or too many parents.");
    return false;
}

fn gem_tags(d: GemData&, index: storage::Index&, row: i64, tags: u8[>..]&, help: u8[>..]&, err: u8[>..]&) -> bool {
    let base = gem_table(d, "BaseItemTypes");
    let tags_table = gem_table(d, "Tags");
    let item_tags, has_tags = gem_list(base, row, "Tags");
    if has_tags {
        for j in item_tags.count {
            let tr = item_tags.integer(j);
            if tr >= 0 && tr < tags_table.count { gem_comma(tags, gem_text(tags_table, tr, "Id")); }
        }
    }
    return gem_it_chain(d.root, index, gem_text(base, row, "Id"), tags, help, false, err)
        && gem_it_chain(d.root, index, gem_text(base, row, "InheritsFrom"), tags, help, true, err);
}

struct GemField { key: const u8[:], value: const u8[:] }
struct GemOrder { group: i64, index: i64, sub: i64, tail: const u8[:] }

fn gem_field_order(key: u8[:]) -> GemOrder {
    for k, i in ["gem_format", "name", "class_id", "rarity_id", "base_item", "metadata_id", "base_item_id", "gem_effect_id", "skill_id", "active_skill_name", "additional_skill_ids", "size_x", "size_y", "tags", "inventory_icon", "skill_icon", "skill_card_cover"] {
        if key == k { return GemOrder { 0, i, 0, "" }; }
    }
    for k, i in ["gem_tags", "gem_tier", "support_item_level", "gem_min_level", "drop_level", "required_level", "required_strength", "required_dexterity", "required_intelligence", "strength_percent", "dexterity_percent", "intelligence_percent", "item_class_id_restriction", "equipment_requirement"] {
        if key == k { return GemOrder { 1, i, 0, "" }; }
    }
    for k, i in ["quality", "is_support", "support_gem_category", "cast_time", "gem_description", "description", "help_text", "stat_text", "static_stat_text"] {
        if key == k { return GemOrder { 2, i, 0, "" }; }
    }
    if key == "gem_quality_stats" { return GemOrder { 3, 0, 0, "" }; }
    for k, i in ["gem_static", "gem_level_count", "gem_fixed_level", "gem_levels", "gem_stats", "gem_level_text"] {
        if key == k { return GemOrder { 4, i, 0, "" }; }
    }
    for k, i in ["flavour_text", "release_version", "removal_version"] {
        if key == k { return GemOrder { 5, i, 0, "" }; }
    }
    if starts_with(key, "skill_section") {
        let pos = "skill_section".len;
        var end = pos;
        while end < key.len && gem_is_digit(key[end]) { end++; }
        if end > pos && end < key.len && key[end] == '_' {
            let rest = key[end + 1..];
            let n, ok = parse_int(key[pos..end]);
            if ok && rest == "name" { return GemOrder { 2, 100, n, "0" }; }
            if ok && rest == "kind" { return GemOrder { 2, 100, n, "1" }; }
            if ok && rest == "text" { return GemOrder { 2, 100, n, "2" }; }
        }
    }
    if starts_with(key, "quality_type") || starts_with(key, "level") {
        let quality = starts_with(key, "quality_type");
        let pos = if quality { "quality_type".len } else { "level".len };
        var end = pos;
        while end < key.len && gem_is_digit(key[end]) { end++; }
        if end > pos && end < key.len && key[end] == '_' && end + 1 < key.len {
            let n, ok = parse_int(key[pos..end]);
            if ok { return GemOrder { if quality { 3 } else { 4 }, -1, n, key[end + 1..] }; }
        }
    }
    if starts_with(key, "implicit") || starts_with(key, "explicit") {
        let implicit = starts_with(key, "implicit");
        let pos = if implicit { "implicit".len } else { "explicit".len };
        var end = pos;
        while end < key.len && gem_is_digit(key[end]) { end++; }
        if end > pos && end < key.len && key[end] == '_' && end + 1 < key.len {
            let n, ok = parse_int(key[pos..end]);
            if ok { return GemOrder { 2, if implicit { 60 } else { 70 }, n, key[end + 1..] }; }
        }
    }
    return GemOrder { 2, 50, 0, key };
}

struct GemOrderedField { field: GemField, order: GemOrder }

fn gem_order_less(x: GemOrder, y: GemOrder) -> bool {
    if x.group != y.group { return x.group < y.group; }
    if x.index != y.index { return x.index < y.index; }
    if x.sub != y.sub { return x.sub < y.sub; }
    return compare(x.tail, y.tail) < 0;
}

fn gem_field_add(fields: GemField[>..]&, store: u8[>..]&, key: const u8[:], value: u8[:]) {
    fields.push(GemField { key: key, value: gem_keep(store, value) });
}

fn gem_table_field(key: u8[:]) -> bool {
    return key == "gem_static" || key == "gem_levels" || key == "gem_stats" || key == "gem_quality_stats" || key == "gem_level_text";
}

fn gem_cells(line: u8[:], prose: bool) -> const u8[:][>..] {
    if prose {
        let level, value, ok = split_once(line, ';');
        if ok { return [trim(level), trim(value)]; }
    }
    let cells = split(line, ';');
    for &cell in cells { cell = trim(cell); }
    return cells;
}

fn gem_align(out: u8[>..]&, f: GemField) {
    var widths:  i64[>..]         = [];
    var cells:   const u8[:][>..] = [];
    var lengths: i64[>..]         = [];
    for line in split(f.value, '\n') {
        if trim(line).len == 0 { continue; }
        let row = gem_cells(line, f.key == "gem_level_text");
        for cell, j in row {
            var n = 0;
            each_utf8(cell) { cp => n++; };
            if j == widths.len { widths.push(n); }
            else { widths[j] = max(widths[j], n); }
            cells.push(cell);
            lengths.push(n);
        }
    }
    for cell, i in cells {
        let j = i % widths.len;
        if j == 0 { out.push('\n'); }
        else { out.append(" ;"); if cell.len > 0 || j + 1 < widths.len { out.push(' '); } }
        out.append(cell);
        if j + 1 < widths.len {
            for n in widths[j] - lengths[i] { out.push(' '); }
        }
    }
}

fn gem_format_fields(fields: GemField[:]) -> u8[>..] {
    var sorted: GemOrderedField[>..] = [];
    for f in fields { sorted.push(GemOrderedField { f, gem_field_order(f.key) }); }
    sort(sorted) { a, b => gem_order_less(a.order, b.order) };
    var out = str("{{Item\n");
    for entry in sorted {
        let f = entry.field;
        var part: u8[>..] = [];
        if gem_table_field(f.key) { gem_align(part, f); }
        else if entry.order.index == 100 && ends_with(f.key, "_text") {
            var start = 0;
            while start < f.value.len && f.value[start] == '\n' { start++; }
            part.push('\n');
            part.append(f.value[start..]);
        } else if (f.key == "stat_text" || f.key == "static_stat_text" || (entry.order.index == -1 && entry.order.tail == "stat_text")) && !contains(trim(f.value), '\n') {
            part.push('\n');
            format_replaced(part, trim(f.value), "<br>", "<br>\n");
        }
        let text = if part.len > 0 { part[..] } else { f.value };
        format(out, "|", f.key, " =", if starts_with(text, "\n") { "" } else { " " });
        game::wiki_argument(out, text);
        out.push('\n');
    }
    out.append("}}");
    return out;
}

fn gem_render_uncut(d: GemData&, index: storage::Index&, row: i64, body: u8[>..]&, err: u8[>..]&) -> bool {
    let base = gem_table(d, "BaseItemTypes");
    let classes = gem_table(d, "ItemClasses");
    let cls_row = gem_ref(base, row, "ItemClass");
    if cls_row < 0 || cls_row >= classes.count { err.append(str("Missing item class for gem.")); return false; }
    let cls_id = gem_text(classes, cls_row, "Id");
    let base_id = gem_text(base, row, "Id");
    let raw_name = gem_text(base, row, "Name");
    var desc_key: const u8[:] = "";
    var help_key: const u8[:] = "";
    if cls_id == "UncutSkillGemStackable" {
        desc_key = if find(base_id, "Quest") >= 0 { "SkillGemBlueTextNoLevel" } else { "SkillGemBlueText" };
        help_key = "ItemDescriptionUncutSkillGem";
    } else if cls_id == "UncutSupportGemStackable" {
        desc_key = "SupportGemBlueTextNoLevel";
        help_key = "ItemDescriptionUncutSupportGem";
    } else if cls_id == "UncutReservationGemStackable" {
        desc_key = "PersistentBuffSkillGemBlueText";
        help_key = "ItemDescriptionUncutBuffGem";
    } else {
        err.append(str("Skill gem export is not implemented natively yet: ", raw_name));
        return false;
    }
    var desc_raw: u8[>..] = [];
    var help_raw: u8[>..] = [];
    if !gem_client_string(d, desc_key, desc_raw) { err.append(str("Unknown client string: ", desc_key)); return false; }
    if !gem_client_string(d, help_key, help_raw) { err.append(str("Unknown client string: ", help_key)); return false; }
    var desc: u8[>..] = [];
    format_replaced(desc, desc_raw, "{0}", "#");
    var tags: u8[>..] = [];
    var hint: u8[>..] = [];
    if !gem_tags(d, index, row, tags, hint, err) { return false; }
    var store:  u8[>..]       = [];
    var fields: GemField[>..] = [];
    var progress = GemProgression {};
    let reason = pack_gem(progress, fields, store);
    if reason.len > 0 { err.append(reason); return false; }
    gem_field_add(fields, store, "name", raw_name);
    gem_field_add(fields, store, "class_id", cls_id);
    gem_field_add(fields, store, "rarity_id", "normal");
    gem_field_add(fields, store, "metadata_id", base_id);
    gem_field_add(fields, store, "size_x", str(gem_int(base, row, "Width")));
    gem_field_add(fields, store, "size_y", str(gem_int(base, row, "Height")));
    gem_field_add(fields, store, "tags", tags);
    if cls_id != "Active Skill Gem" && cls_id != "Meta Skill Gem" && cls_id != "InstanceLocalItem" {
        gem_field_add(fields, store, "drop_level", str(gem_int(base, row, "DropLevel")));
    }
    let flavour_row = gem_ref(base, row, "FlavourText");
    if flavour_row >= 0 {
        let flavours = gem_table(d, "FlavourText");
        if flavour_row < flavours.count {
            gem_field_add(fields, store, "flavour_text", gem_text(flavours, flavour_row, "Text"));
        }
    }
    gem_field_add(fields, store, "description", desc);
    gem_field_add(fields, store, "help_text", help_raw);
    body.append(gem_format_fields(fields[..]));
    return true;
}

struct GemMatch { base_row: i64, primary: bool }
root struct GemExport {
    text:  u8[>..] = [],
    error: u8[>..] = [],
}

fn gem_export_uncut(root: u8[:], build: u8[:], lang: u8[:], query: u8[:], effect: u8[:], out: GemExport&) -> bool {
    out.text.clear();
    out.error.clear();
    var d = GemData { root, build, lang, [], [], dictionary<const u8[:], game::Table> {} };
    var err: u8[>..] = [];
    let tables = ["BaseItemTypes", "ItemClasses", "ClientStrings", "SkillGems", "GemEffects", "GrantedEffects", "Tags", "FlavourText"];
    if !gem_load_tables(d, tables[..], 4, err) { out.error.append(err); return false; }
    let base_tbl = gem_table(d, "BaseItemTypes");
    let classes = gem_table(d, "ItemClasses");
    let skillgems = gem_table(d, "SkillGems");
    let effects = gem_table(d, "GemEffects");
    let granted = gem_table(d, "GrantedEffects");
    let query_folded = gem_fold(query, 0);
    let by_id = starts_with(query_folded, "metadata/");
    var head: i64[>..] = [];
    for i in base_tbl.count { head.push(-1); }
    var node_row:  i64[>..] = [];
    var node_next: i64[>..] = [];
    for kk in skillgems.count {
        let k = skillgems.count - 1 - kk;
        let b = gem_ref(skillgems, k, "BaseItemType");
        if b < 0 || b >= base_tbl.count { continue; }
        node_row.push(k);
        node_next.push(head[b]);
        head[b] = node_row.len - 1;
    }
    var store:   u8[>..]          = [];
    var names:   const u8[:][>..] = [];
    var matches: GemMatch[>..]    = [];
    for i in base_tbl.count {
        let cls_row = gem_ref(base_tbl, i, "ItemClass");
        if cls_row < 0 || cls_row >= classes.count { continue; }
        let cls_id = gem_text(classes, cls_row, "Id");
        let is_uncut = cls_id == "UncutSkillGemStackable" || cls_id == "UncutSupportGemStackable" || cls_id == "UncutReservationGemStackable";
        let is_gem = is_uncut || cls_id == "Active Skill Gem" || cls_id == "Meta Skill Gem" || cls_id == "Support Skill Gem";
        if !is_gem { continue; }
        let base_id = gem_text(base_tbl, i, "Id");
        if by_id && gem_fold(base_id, 0) != query_folded { continue; }
        let raw_name = gem_text(base_tbl, i, "Name");
        if raw_name.len == 0 || find(raw_name, "[DNT") >= 0 || find(raw_name, "[UNUSED") >= 0 { continue; }
        var var_effects: i64[>..] = [];
        var node = head[i];
        while node >= 0 {
            let g = node_row[node];
            let vaal = gem_int(skillgems, g, "IsVaalVariant") != 0;
            let xs, is_list = gem_list(skillgems, g, "GemEffects");
            if is_list {
                for j in xs.count {
                    let ev = xs.integer(j);
                    if ev < 0 || ev >= effects.count { continue; }
                    let gr = gem_ref(effects, ev, "GrantedEffect");
                    if gr < 0 || gr >= granted.count { continue; }
                    let ename = gem_text(effects, ev, "Name");
                    if find(ename, "[DNT") >= 0 { continue; }
                    if vaal && gem_int(effects, ev, "ItemColor") != 3 { continue; }
                    if effect.len > 0 && gem_text(granted, gr, "Id") != effect { continue; }
                    var_effects.push(ev);
                }
            }
            node = node_next[node];
        }
        if effect.len > 0 && var_effects.len == 0 { continue; }
        if var_effects.len == 0 && !is_uncut { continue; }
        let display = gem_name(raw_name);
        names.push(gem_keep(store, display));
        let primary = by_id || query_folded == gem_fold(raw_name, 0) || gem_name_matches(query_folded, display, base_id);
        var any_match = primary;
        for ev in var_effects {
            let ename = gem_text(effects, ev, "Name");
            if ename.len == 0 { continue; }
            let alias = gem_name(ename);
            names.push(gem_keep(store, alias));
            if !any_match && gem_name_matches(query_folded, alias, base_id) { any_match = true; }
        }
        if any_match { matches.push(GemMatch { i, primary }); }
    }
    if matches.len == 0 {
        if effect.len > 0 {
            out.error.append(str("No matching PoE 2 gem: ", gem_repr(query), " with granted effect ", gem_repr(effect), ".\nCheck the granted effects with pypoe gem inspect NAME or pypoe gem inspect --id ID."));
        } else {
            let hint = gem_suggestion(names[..], query);
            out.error.append(str("No matching PoE 2 gem: ", gem_repr(query), ".", hint, "\nFind names with pypoe gem find TEXT."));
        }
        return false;
    }
    if matches.len > 6 {
        out.error.append(str(matches.len, " gems match ", gem_repr(query), ". Choose a full name from pypoe gem find."));
        return false;
    }
    if matches.len > 1 {
        var choices: u8[>..] = [];
        var ids:     u8[>..] = [];
        for m in matches {
            let bid = gem_text(base_tbl, m.base_row, "Id");
            if choices.len > 0 { choices.append(", "); ids.append(", "); }
            choices.append(gem_qualified(query, bid));
            ids.append(bid);
        }
        out.error.append(str("Ambiguous gem name ", gem_repr(query), ". Choose ", choices, " or use --id with an exact metadata ID: ", ids));
        return false;
    }
    var paths: u8[][>..] = [];
    gem_paths(paths, base_tbl, matches[0].base_row);
    gem_parents(paths);
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index) { out.error.append("Cannot read gem index."); return false; }
    return gem_render_uncut(d, index, matches[0].base_row, out.text, out.error);
}
