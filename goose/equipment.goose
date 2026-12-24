import std;
import regex;
import dictionary;
import item_components;
import item_currency1;
import item_identity1;
import item_titles;
import item_soulcores;
import item_outcomes;
import item_charms;
import gems from "./gems";

fn item_path(id: i64, lang: u8[:], table: u8[:]) -> u8[>..] {
    return str(if id == 1 { "Data/" } else { "Data/Balance/" }, if lang == "English" { "" } else { lang }, if lang == "English" { "" } else { "/" }, table, ".datc64");
}

fn comma(out: u8[>..]&, value: u8[:]) {
    if value.len == 0 { return; }
    if out.len > 0 { out.append(", "); }
    out.append(value);
}

struct Definition { parent: const u8[:], tags: const u8[:], rarities: const u8[:], help: const u8[:], function_text: const u8[:], quest: bool }
root struct Definitions { bytes: u8[>..], cache: dictionary<const u8[:], Definition> }
fn retain(bytes: u8[>..]&, value: u8[:]) -> const u8[:] {
    let at = bytes.len;
    bytes.append(value);
    return bytes[at..];
}
fn merge_definition_labels(labels: u8[>..]&, values: u8[:]) {
    for chunk in split(values, ',') {
        let term = trim(chunk);
        if term.len == 0 { continue; }
        var found = false;
        for previous in split(labels, ',') { if trim(previous) == term { found = true; break; } }
        if !found { comma(labels, term); }
    }
}

fn inherit_item(root: u8[:], base: u8[:], defs: Definitions&, index: storage::Index&, tags: u8[>..]&, rarities: u8[>..]&, help: u8[>..]&, function_text: u8[>..]&, quest: bool&) {
    var current = str(base);
    for depth in 32 {
        if current == "nothing" || current.len == 0 { return; }
        if !storage::safe(current) { fail("Invalid item definition path."); }
        if !defs.cache.contains(current) {
            var bytes: u8[>..] = [];
            let path = str(current, ".it");
            var present = false;
            var found = storage::load_checked(root, path, index, bytes, present);
            if !found && !present && index.seed != 0 && !index.entries.contains(storage::key(path, index.seed)) {
                var other = storage::Index {};
                if !storage::index_data(root, [path[..]], other) { fail(str("Cannot read item definition index: ", current)); }
                found = storage::load_checked(root, path, other, bytes, present);
            }
            if !found {
                if !present && depth == 0 { return; }
                fail(str("Missing item definition: ", current));
            }
            if bytes.len < 2 || bytes.len % 2 != 0 { fail("Invalid item definition."); }
            bytes.push(0); bytes.push(0);
            var pos = if bytes[0] == 255 && bytes[1] == 254 { 2 } else { 0 };
            let text, ok = game::utf16(bytes, pos, false);
            if !ok { fail("Invalid UTF-16 item definition."); }
            var own_tags:     u8[>..]     = [];
            var mods:         u8[>..]     = [];
            var parent:       const u8[:] = text[..0];
            var description:  const u8[:] = text[..0];
            var function_key: const u8[:] = text[..0];
            var is_quest = false;
            for line in split(text, '\n') {
                if trim(line) == "client" { break; }
                if trim(line) == "Quest" { is_quest = true; }
                let parts = split(line, '"');
                if parts.len < 3 { continue; }
                let key = trim(parts[0]);
                if key == "extends" { parent = parts[1]; }
                if key == "description_text =" { description = parts[1]; }
                if key == "function_text =" { function_key = parts[1]; }
                if key == "tag =" { comma(own_tags, parts[1]); }
                if key == "enable_rarity =" { comma(mods, parts[1]); }
            }
            let d = Definition { retain(defs.bytes, parent), retain(defs.bytes, own_tags), retain(defs.bytes, mods), retain(defs.bytes, description), retain(defs.bytes, function_key), is_quest };
            defs.cache.insert(retain(defs.bytes, current), d);
        }
        let d = defs.cache.get(current);
        guard d else { return; }
        merge_definition_labels(tags, d.tags); merge_definition_labels(rarities, d.rarities);
        quest = quest || d.quest;
        if function_text.len == 0 { function_text.append(d.function_text); }
        if help.len == 0 { help.append(d.help); }
        current.clear(); current.append(d.parent);
    }
    fail("Item definition inheritance cycle or too many parents.");
}

struct ItemFilter { pattern: regex::Regex, active: bool, anchored: bool, suffix: bool }

fn item_filter(text: u8[:], option: u8[:]) -> ItemFilter {
    let anchored = starts_with(text, "^");
    let suffix = ends_with(text, "$") && !ends_with(text, "\\$");
    let start = if anchored { 1 } else { 0 };
    let end = if suffix { text.len - 1 } else { text.len };
    var error: u8[>..] = [];
    let pattern = regex::compile(text[start..end], error);
    if error.len > 0 { usage("item export", str("argument ", option, ": invalid regular expression: ", error)); }
    return ItemFilter { pattern, text.len > 0, anchored, suffix };
}

fn accepts(filter: ItemFilter&, text: u8[:]) -> bool {
    if !filter.active { return true; }
    let a, b = regex::find(filter.pattern, text);
    return a >= 0 && (!filter.anchored || a == 0) && (!filter.suffix || b == text.len);
}

struct Parts { req: i64 = -1, weapon: i64 = -1, shield: i64 = -1, armour: i64 = -1, flask: i64 = -1 }
fn equipment(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, lua: bool, out: Drafts&, maps: MapItem[:], images: bool, art: Drafts&, name_filter: ItemFilter&, id_filter: ItemFilter&) {
    equipment_rows(root, build, lang, r, lua, maps, images, art, name_filter, id_filter, null, true) { name, kind, id, body, hold, mapping =>
        let stem = str(if mapping { "map_" } else { "item_" }, if mapping { filename(map_label(id, name)) } else { filename(name) });
        let label = str(stem, if lua { ".lua" } else { ".txt" });
        if hold.len > 0 { page_review(out, label, body, hold, str(stem, ".txt")); }
        else { page(out, label, body); }
    };
}

fn equipment_rows<F>(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, lua: bool, maps: MapItem[:], images: bool, art: Drafts&, name_filter: ItemFilter&, id_filter: ItemFilter&, job: BatchPages? = null, file_labels: bool = false) {
    let first = r.game_id == 1;
    let requirements = if first { "ComponentAttributeRequirements" } else { "AttributeRequirements" };
    let tables: const u8[:][] = ["BaseItemTypes", "ItemClasses", requirements, "WeaponTypes", "ShieldTypes", "ArmourTypes", "Flasks", "ComponentCharges", "FlavourText", "Tags", "ItemVisualIdentity"];
    var data:   u8[>..]           = [];
    var fields: game::Column[>..] = [];
    var loaded: game::Table[>..]  = [];
    wiki_tables(root, build, lang, r.game_id, tables[..if images { tables.len } else { tables.len - 1 }], 2, data, fields, loaded);
    let english = loaded.len;
    if r.english_links && lang != "English" && lang.len != 0 {
        wiki_tables(root, build, "English", r.game_id, tables[..1], 0, data, fields, loaded);
    }
    let base = loaded[0]; let classes = loaded[1]; let req = loaded[2]; let weapon = loaded[3]; let shield = loaded[4]; let armour = loaded[5]; let flasks = loaded[6]; let charges = loaded[7]; let flavours = loaded[8]; let tags = loaded[9];
    let class_col = base.column(if first { "ItemClassesKey" } else { "ItemClass" });
    let id_col = base.column("Id"); let name_col = base.column("Name");
    let class_id = classes.column("Id"); let class_name = classes.column("Name");
    var hidden_tag_row = -1; var scarab_tag = -1;
    if first { for row in tags.count { if field_text(tags, row, tags.column("Id")) == "scarab" { scarab_tag = row; break; } } }
    if !first {
        for row in tags.count { if field_text(tags, row, tags.column("Id")) == "demigods" { hidden_tag_row = row; break; } }
    }
    var allowed: bool[>..] = [];
    let by_class = r.classes.len + r.class_ids.len > 0;
    for i in classes.count { allowed.push(!by_class); }
    for n in r.classes.len + r.class_ids.len {
        let by_id = n >= r.classes.len;
        let term = if by_id { r.class_ids[n - r.classes.len] } else { r.classes[n] };
        var found = false;
        for i in classes.count {
            if field_text(classes, i, if by_id { class_id } else { class_name }) == term { allowed[i] = true; found = true; }
        }
        if !found { fail(str("Unknown item class: ", term)); }
    }
    var parts: Parts[>..] = [];
    var ids = dictionary<const u8[:], i64> {};
    for i in base.count {
        parts.push(Parts {});
        if first { ids.insert(retain(data, field_text(base, i, id_col)), i); }
    }
    var ambiguous = dictionary<i64, bool> {};
    for j in 5 {
        let t = loaded[j + 2];
        let ref_col = t.column(if first { "BaseItemTypesKey" } else { "BaseItemType" });
        for k in t.count {
            var row = linked(t, k, ref_col);
            if first && j == 0 {
                let found = ids.get(field_text(t, k, ref_col));
                guard found else { continue; }
                row = found;
            }
            if row < 0 || row >= base.count { continue; }
            fn verified_component(previous: i64) -> i64 {
                if previous >= 0 { ambiguous.insert(row, true); }
                return k;
            }
            if j == 0 { parts[row].req = verified_component(parts[row].req); }
            if j == 1 { parts[row].weapon = k; }
            if j == 2 { parts[row].shield = verified_component(parts[row].shield); }
            if j == 3 { parts[row].armour = verified_component(parts[row].armour); }
            if j == 4 { parts[row].flask = k; }
        }
    }
    var charge_rows = dictionary<const u8[:], i64> {};
    let charge_key = charges.column("BaseItemTypesKey");
    for row in charges.count { charge_rows.insert(retain(data, field_text(charges, row, charge_key)), row); }
    var client_data: u8[>..] = [];
    let client_columns = game::schema(r.game_id, build, "ClientStrings");
    var help_text = dictionary<const u8[:], const u8[:]> {};
    var excluded = dictionary<const u8[:], bool> {};
    var compiled: regex::Regex[>..] = [];
    var patterns = dictionary<const u8[:], regex::Regex?> {};
    exclusions(excluded, compiled, patterns, false, first);
    let domain = base.column("ModDomain");
    let implicit_col = base.column(if first { "Implicit_ModsKeys" } else { "Implicit_Mods" });
    var extra = ItemComponents {};
    var waystones = ItemWaystones {};
    var charms = ItemCharms {};
    var souls = ItemSoulcores {};
    var outcomes = ItemOutcomes {};
    var titles = ItemTitles {}; var identities1 = ItemIdentity1 {};
    var old_currency = ItemCurrency1 {}; var old_rich = HarvestLinks {};
    let mapping = maps.len > 0;
    let first_item = first && !mapping;
    if !first || first_item {
        titles.article_rules(first);
        for row in base.count {
            let code = linked(base, row, class_col);
            if code < 0 || code >= classes.count { continue; }
            let name, ok = base.text(row, name_col);
            if !ok || name.len == 0 { continue; }
            let item_id, found = base.text(row, id_col);
            if !found { continue; }
            let kind = field_text(classes, code, class_id);
            let equip = linked(base, row, domain) == 1;
            if excluded_item(kind, item_id, !first && equip, excluded, patterns) { continue; }
            var hidden = false;
            if equip && hidden_tag_row >= 0 {
                let ts, valid = base.list(row, base.column("Tags"));
                if valid { for k in ts.count { if ts.integer(k) == hidden_tag_row { hidden = true; break; } } }
            }
            if first_item {
                if kind == "MapFragment" && scarab_tag >= 0 { let ts = list_at(base, row, "TagsKeys"); for k in ts.count { if !ts.missing(k) && ts.integer(k) == scarab_tag { hidden = true; break; } } }
                if kind == "StackableCurrency" { init_item_currency1(old_currency, old_rich, root, build, lang, base); let curr = old_currency.currency.get(row); if curr && text_at(old_currency.tables[0], curr, "Action") == "corrupt_relic" { hidden = true; } }
            }
            if !hidden { titles.sibling(name, row); }
        }
    }
    var item_links = game::Links {};
    var mod_data: u8[>..] = [];
    let mod_columns = game::schema(r.game_id, build, "Mods");
    var grants = ItemGrants {};
    let inherent_classes = split(embed_file("data/inherent-classes.tsv"), '\t');
    var defs = Definitions { [], dictionary<const u8[:], Definition> {} };
    var definition_paths: u8[][>..] = [];
    if maps.len > 0 {
        for entry in maps { gem_paths(definition_paths, base, entry.base); }
    } else {
        for row in base.count { gem_paths(definition_paths, base, row); }
    }
    gem_parents(definition_paths);
    var definition_index = storage::Index {};
    if !storage::index_data(root, definition_paths[..], definition_index) { fail("Cannot read item definition index."); }
    let terms = if mapping { r.ids[..0] } else if r.ids.len > 0 { r.ids } else { r.names };
    var groups = dictionary<const u8[:], i64> {};
    var matches = game::RowLinks {};
    var indexed = terms.len > 1;
    if indexed {
        for term, n in terms { groups.insert(term, n); }
        matches.init(terms.len, base.count);
        for i in base.count {
            let cls = linked(base, i, class_col);
            if cls < 0 || cls >= classes.count || !allowed[cls] { continue; }
            let name, named = base.text(i, name_col);
            if !named { indexed = false; break; }
            if name.len == 0 || find(name, "[DNT") >= 0 || (!first && find(name, "[UNUSED") >= 0) { continue; }
            fn match_key(key: u8[:]) {
                let group = groups.get(key);
                if group { matches.add(group, i); }
            }
            if r.ids.len == 0 { match_key(name); }
            else {
                let id, valid = base.text(i, id_col);
                if !valid { indexed = false; break; }
                match_key(id);
            }
        }
    }
    for n in max(1, terms.len) {
        var found_item = false;
        var rows: i64[>..] = [];
        if indexed {
            let group = groups.get(terms[n]);
            if group { matches.rows(group) { row => rows.push(row); }; }
        }
        for pos in (if indexed { rows.len } else if mapping { maps.len } else { base.count }) {
            let i = if indexed { rows[pos] } else if mapping { maps[pos].base } else { pos };
            let cls = linked(base, i, class_col);
            if cls < 0 || cls >= classes.count || !allowed[cls] { continue; }
            let name = field_text(base, i, name_col);
            if find(name, "[DNT") >= 0 || (!first && find(name, "[UNUSED") >= 0) { continue; }
            if !name_filter.accepts(name) { continue; }
            if !mapping && r.names.len > 0 && name != terms[n] { continue; }
            let id = field_text(base, i, id_col);
            if r.ids.len > 0 && id != terms[n] { continue; }
            if !id_filter.accepts(id) { continue; }
            let kind = field_text(classes, cls, class_id);
            if first && !mapping && excluded_item(kind, id, false, excluded, patterns) { continue; }
            if !first && excluded_item(kind, id, linked(base, i, domain) == 1, excluded, patterns) { continue; }
            let first_components = first && !mapping && (item1_currency_kind(kind) || kind == "QuestItem");
            if first_components {
                if !old_currency.links_ready { old_currency.links_ready = true; item_links.init_links(true); }
                init_item_currency1(old_currency, old_rich, root, build, lang, base);
                if kind == "StackableCurrency" {
                    let row = old_currency.currency.get(i);
                    if row && text_at(old_currency.tables[0], row, "Action") == "corrupt_relic" { continue; }
                }
                if kind == "MapFragment" && scarab_tag >= 0 {
                    let src_tags = list_at(base, i, "TagsKeys"); var scarab = false;
                    for k in src_tags.count { if !src_tags.missing(k) && src_tags.integer(k) == scarab_tag { scarab = true; break; } }
                    if scarab { continue; }
                }
            }
            let currency_kind = !first && item_currency_kind(kind);
            let quest_kind = !first && kind == "QuestItem";
            let spirit_kind = !first && kind == "Sceptre";
            if hidden_tag_row >= 0 && linked(base, i, domain) == 1 {
                let ts, ok = base.list(i, base.column("Tags"));
                if !ok { fail("Invalid item tags."); }
                var hidden = false;
                for k in ts.count {
                    if ts.integer(k) == hidden_tag_row { hidden = true; break; }
                }
                if hidden { continue; }
            }
            if name.len == 0 { if job { job.skipped++; } continue; }
            if currency_kind || quest_kind || spirit_kind {
                extra.load_item_components(item_links, root, build, lang);
            }
            let currency = extra.currency.get(i);
            let quest = extra.quest.get(i);
            let spirit = extra.spirit.get(i);
            if quest_kind && !quest { if job { job.skipped++; } continue; }
            let has_grants = !first && (any(inherent_classes) { cls => cls == kind });
            if has_grants { grants.load_item_grants(root, build, lang, base.count); }
            var body = str(if lua { "return {\n" } else { "{{Item" });
            let ordered = first || lua;
            var projected:        GemField[>..] = [];
            var projection_bytes: u8[>..]       = [];

            fn prefix(key: u8[:]) {
                format(body, "\n|", key);
                if first { for k in max(0, 39 - key.len) { body.push(' '); } }
                body.append(" = ");
            }
            fn put(key: u8[:], value: u8[:]) {
                if !first || first_item { set_item_field(projected, projection_bytes, key, value); }
                else if lua { lua_field(body, key, value); }
                else { prefix(key); body.append(value); }
            }
            fn number(label: u8[:], value: i64, scale: i64 = 1) {
                if value <= 0 && label != "movement_speed" && label != "block" && !(value == 0 && !first && label == "critical_strike_chance") { return; }
                if value == 0 && label == "movement_speed" { return; }
                var rendered = str(""); game::append_equipment_number(rendered, value, scale);
                put(label, rendered);
            }
            if ordered { put("rarity_id", "normal"); }
            put("name", name);
            put("class_id", if !first && kind == "AtlasCurrency" { "MapFragment" } else { kind });
            if !ordered { put("rarity_id", "normal"); put("metadata_id", id); }
            number("size_x", linked(base, i, base.column("Width")));
            number("size_y", linked(base, i, base.column("Height")));
            var labels: u8[>..] = []; var rarities: u8[>..] = [];
            let refs, ok = base.list(i, base.column(if first { "TagsKeys" } else { "Tags" }));
            if !ok { fail("Invalid item tags."); }
            for k in refs.count { comma(labels, field_text(tags, refs.integer(k), tags.column("Id"))); }
            var help: u8[>..] = [];
            let parent = field_text(base, i, base.column("InheritsFrom"));
            var function_text = str(""); var is_quest = false; var inherited = str("");
            if !first || first_item { inherit_item(root, id, defs, definition_index, inherited, rarities, help, function_text, is_quest); }
            if parent.len > 0 && (file_exists(str(root, "/", parent, ".it")) || starts_with(parent, "Metadata/")) {
                inherit_item(root, parent, defs, definition_index, inherited, rarities, help, function_text, is_quest);
            }
            comma(labels, inherited);
            if !first && is_quest && kind == "StackableCurrency" { put("class_id", "QuestItem"); }
            fn inherited_text(source_key: u8[:], output_key: u8[:]) {
                if source_key.len == 0 { return; }
                if !help_text.contains(source_key) {
                    if client_data.len == 0 {
                        var source: u8[>..] = [];
                        if !storage::extract(root, item_path(r.game_id, lang, "ClientStrings"), source) { fail("Cannot read ClientStrings."); }
                        client_data.append(source);
                    }
                    let clients = opened(client_data, client_columns, "ClientStrings");
                    let key = clients.column("Id");
                    for row in clients.count {
                        if field_text(clients, row, key) != source_key { continue; }
                        let raw = field_text(clients, row, clients.column("Text"));
                        var text: u8[>..] = [];
                        var at = 0;
                        while at < raw.len {
                            if !first && raw[at] == '[' {
                                let end = find(raw[at..], "]");
                                if end > 1 {
                                    let target, display, pair = split_once(raw[at + 1..at + end], '|');
                                    format(text, "[[", target);
                                    if pair && target != display { format(text, "|", display); }
                                    text.append("]]"); at += end + 1; continue;
                                }
                            }
                            if raw[at] == '\n' { text.append("<br>"); }
                            else if raw[at] != '\r' { text.push(raw[at]); }
                            at++;
                        }
                        help_text.insert(retain(data, source_key), retain(data, text)); break;
                    }
                }
                let value = help_text.get(source_key);
                if value { put(output_key, value); }
            }
            fn flavour() {
                let f = linked(base, i, base.column(if first { "FlavourTextKey" } else { "FlavourText" }));
                if f >= 0 {
                    let raw = field_text(flavours, f, flavours.column("Text"));
                    if first_item { init_item_currency1(old_currency, old_rich, root, build, lang, base); put("flavour_text", item1_lines(harvest_tags(raw, old_rich, false))); }
                    else { put("flavour_text", game::flavour_text(raw)); }
                }
            }
            fn implicit_fields() {
                let mods, valid = base.list(i, implicit_col);
                if !valid { fail("Invalid implicit modifier list."); }
                var default_belt = !first && kind == "Belt";
                if mods.count == 0 && default_belt { put("implicit1", "BeltImplicitCharmSlots2"); }
                if mods.count > 0 {
                    if mod_data.len == 0 {
                        var raw: u8[>..] = [];
                        if !storage::extract(root, item_path(r.game_id, "English", "Mods"), raw) { fail("Cannot read Mods."); }
                        mod_data.append(raw);
                    }
                    let modifiers = opened(mod_data, mod_columns, "Mods");
                    let key = modifiers.column("Id");
                    if default_belt {
                        for j in mods.count {
                            if starts_with(field_text(modifiers, mods.integer(j), key), "BeltImplicitCharmSlots") { default_belt = false; break; }
                        }
                        if default_belt { put("implicit1", "BeltImplicitCharmSlots2"); }
                    }
                    for j in mods.count { put(str("implicit", j + (if default_belt { 2 } else { 1 })), field_text(modifiers, mods.integer(j), key)); }
                }
            }
            if ordered { flavour(); }
            else { put("tags", labels); }
            if english < loaded.len && i < loaded[english].count {
                let source = loaded[english];
                if field_text(source, i, id_col) == id {
                    let icon = field_text(source, i, name_col);
                    if icon.len > 0 && icon != name { put("inventory_icon", icon); }
                }
            }
            var level = linked(base, i, base.column("DropLevel"));
            if mapping && kind != "MapKey" { level = if maps[pos].tier == 1 { 58 } else { 66 + maps[pos].tier }; }
            if kind != "InstanceLocalItem" { number("drop_level", level); }
            if ordered {
                if rarities.len > 0 { put("drop_rarities_ids", rarities); }
                put("tags", labels);
                put("metadata_id", id);
                if first_item { inherited_text(function_text, "description"); }
                inherited_text(help, "help_text");
                implicit_fields();
                if first_item {
                    let enchants = list_at(base, i, "TalismanEnchants");
                    if enchants.count > 0 { init_item_currency1(old_currency, old_rich, root, build, lang, base);
                        for k in enchants.count { if !enchants.missing(k) { put(str("enchantment", k + 1), text_at(old_currency.tables[8], enchants.integer(k), "Id")); } }
                    }
                }
            }
            let p = parts[i];
            // Limit review to the Shield component plan verified against both Python exporters.
            let review_shield = kind == "Shield" && p.armour >= 0 && p.shield >= 0
                && (!first || p.req >= 0) && !ambiguous.contains(i);
            var hold:        u8[>..] = [];
            var range_issue: u8[>..] = [];
            fn issue(reason: u8[:]) {
                if hold.len > 0 { hold.append(". "); }
                hold.append(reason);
            }
            fn attribute(t: game::Table&, row: i64, column: game::Column, key: u8[:]) -> i64 {
                let cells = t.cells(row, column);
                if cells.missing(0) {
                    if review_shield { issue(str("Missing client value for ", key)); }
                    return -1;
                }
                let value = cells.integer(0);
                if review_shield && value < 0 { issue(str("Invalid client value for ", key, ": ", value)); }
                number(key, value);
                return value;
            }
            if p.weapon >= 0 || p.armour >= 0 || p.req >= 0 || p.flask >= 0
                || (!first && (any(["Amulet", "Ring", "Belt", "Quiver", "Wand", "Staff", "TrapTool", "Sceptre"]) { key => key == kind })) {
                number("required_level", level);
            }
            if p.req >= 0 {
                attribute(req, p.req, req.column("ReqStr"), "required_strength");
                attribute(req, p.req, req.column("ReqDex"), "required_dexterity");
                attribute(req, p.req, req.column("ReqInt"), "required_intelligence");
            } else if review_shield {
                issue("No matching AttributeRequirements.dat64 record");
            }
            if p.armour >= 0 {
                for key, j in ["Armour", "Evasion", "EnergyShield", "Ward"] {
                    if !first && j == 3 { continue; }
                    let label = ["armour", "evasion", "energy_shield", "ward"][j];
                    // A client zero is a valid bound even when omitted from the draft.
                    var low: i64 = 0;
                    for suffix in ["Min", "Max"] {
                        let col = armour.column(str(key, if first { suffix } else { "" }));
                        let value = attribute(armour, p.armour, col, str(label, "_", folded(suffix)));
                        if suffix == "Min" { low = value; }
                        else if review_shield && range_issue.len == 0 {
                            if (low < 0) != (value < 0) { format(range_issue, "Incomplete ", label, " range"); }
                            else if low >= 0 && low > value { format(range_issue, "Review ", label, " range before replacing it"); }
                        }
                    }
                }
                number("movement_speed", linked(armour, p.armour, armour.column("IncreasedMovementSpeed")), if first { 1 } else { 100 });
            }
            if p.shield >= 0 { number("block", linked(shield, p.shield, shield.column("Block"))); }
            if p.weapon >= 0 {
                let speed = game::weapon_numeric_value(weapon, p.weapon, 2);
                let crit = linked(weapon, p.weapon, weapon.column(if first { "Critical" } else { "CritChance" }));
                if lua || first_item { number("critical_strike_chance", crit, 100); }
                if speed > 0 { number("attack_speed", speed, 100); }
                if !lua && !first_item { number("critical_strike_chance", crit, 100); }
            }
            fn recovery() {
                if p.flask < 0 { return; }
                let duration = linked(flasks, p.flask, flasks.column("RecoveryTime"));
                if !ordered { number("flask_duration", duration, 10); }
                number("flask_life", linked(flasks, p.flask, flasks.column("LifePerUse")));
                number("flask_mana", linked(flasks, p.flask, flasks.column("ManaPerUse")));
                if ordered { number("flask_duration", duration, 10); }
            }
            fn component_text(key: u8[:], column: u8[:], quest_column: u8[:]) -> bool {
                var raw = str("");
                if currency_kind && currency {
                    raw.append(text_at(extra.tables[0], currency, column));
                } else if quest_kind && quest {
                    let ref = reference(extra.tables[1], quest, quest_column);
                    if ref >= 0 && ref < extra.tables[3].count { raw.append(text_at(extra.tables[3], ref, "Text")); }
                }
                if raw.len == 0 { return false; }
                put(key, item_component_text(item_links, raw, currency_kind));
                return true;
            }
            if ordered { recovery(); }
            if !first {
                if kind != "SoulCore" && !component_text("description", "Description", "Description") { inherited_text(function_text, "description"); }
                if !component_text("help_text", "Directions", "HelpText") && !lua { inherited_text(help, "help_text"); }
            }
            let charge = charge_rows.get(id);
            if charge && p.flask >= 0 {
                number("charges_max", linked(charges, charge, charges.column("MaxCharges")));
                number("charges_per_use", linked(charges, charge, charges.column("PerCharge")));
            }
            if !ordered {
                if rarities.len > 0 { put("drop_rarities_ids", rarities); }
                recovery();
                implicit_fields();
                flavour();
            }
            if has_grants { item_grant_fields(grants, base, i, kind) { key, val => put(key, val); }; }
            if spirit_kind && spirit { put("spirit", str(reference(extra.tables[2], spirit, "SpiritGranted"))); }
            if currency_kind && currency {
                put("stack_size", str(reference(extra.tables[0], currency, "StackSize")));
                number("stack_size_currency_tab", reference(extra.tables[0], currency, "CurrencyTab_StackSize"));
            }
            if p.weapon >= 0 {
                let low = game::weapon_numeric_value(weapon, p.weapon, 0);
                let high = game::weapon_numeric_value(weapon, p.weapon, 1);
                let reach = linked(weapon, p.weapon, weapon.column("RangeMax"));
                if first_item {
                    if low >= 0 { put("physical_damage_min", str(low)); } if high >= 0 { put("physical_damage_max", str(high)); }
                } else {
                    if lua { number("physical_damage_min", low); } number("physical_damage_max", high); if !lua { number("physical_damage_min", low); }
                }
                if lua { number("weapon_range", reach, 10); }
                if !first { number("reload_time", linked(weapon, p.weapon, weapon.column("ReloadTime")), 1000); }
                if !lua { number("weapon_range", reach, 10); }
            }
            if mapping {
                let map = maps[pos]; number("map_tier", map.tier);
                if map.area.len > 0 { put("map_area_id", map.area); }
                number("map_area_level", map.level);
                if map.unique.len > 0 { put("unique_map_area_id", map.unique); number("unique_map_area_level", map.level); }
                put("map_series", map.series); put(if precomposed(id) { "inventory_icon" } else { "map_series_icon" }, map_icon(id, name, map.series));
            }
            if first_components {
                let why = item1_currency_fields(old_currency, old_rich, item_links, kind, i) { key, value => put(key, value); };
                if why.len > 0 { issue(why); }
            }
            var article = str(""); var local = false;
            if !first {
                if !currency && kind == "StackableCurrency" { issue("No matching CurrencyItems.dat64 record"); }
                if kind == "StackableCurrency" && currency {
                    var intro = str("");
                    for field in projected { if field.key == "description" { intro.append(field.value); break; } }
                    item_outcome_fields(outcomes, root, build, lang, base, i, extra.tables[0], currency, intro, hold) { key, value => put(key, value); };
                }
                if p.flask >= 0 && list_at(flasks, p.flask, "UtilityBuff").count > 0 {
                    load_item_charms(charms, root, build, lang, flasks);
                    let buff = charms.rows.get(p.flask);
                    if buff { if buff.text.len > 0 { put("buff_stat_text", buff.text); } if buff.issues.len > 0 { issue(buff.issues); } }
                }
                if kind == "Map" {
                    let why = item_waystone_fields(waystones, root, build, lang, i) { key, value => put(key, value); };
                    if why.len > 0 { issue(why); }
                }
                if kind == "SoulCore" {
                    let why = item_soulcore_fields(souls, root, build, lang, base, i) { key, value => put(key, value); };
                    let soul = souls.items.get(i);
                    if !currency && soul && !soul.currency_optional { issue("No matching CurrencyItems.dat64 record"); }
                    if why.len > 0 { issue(why); }
                }
                var display = str(""); var icon = str("");
                let fixed = titles.article_identity(id, name, lang.len == 0 || lang == "English", display, article, icon);
                let peers = titles.duplicates.get(article);
                if !fixed && peers && peers.count > 1 {
                    if kind != "MapFragment" && kind != "DivinationCard" && kind != "MiscMapItem" {
                        let part = "Metadata/Items/QuestItems/Gallows/Act4/MapFragment";
                        if kind == "QuestItem" && starts_with(id, part) && id.len == part.len + 1 && id[part.len] >= '1' && id[part.len] <= '4' {
                            format(article, " (", id[part.len..], " of 4)");
                        } else {
                            extra.load_item_components(item_links, root, build, lang);
                            if peers.count == 2 && item_quest_pair(extra, base, classes, peers.a, peers.b) {
                                if kind == "QuestItem" { article.append(" (quest item)"); }
                            } else {
                                local = true; icon.clear();
                                if job || file_labels {
                                    titles.item_local_drafts(root, build, lang, base, classes);
                                    let draft = titles.drafts.get(i);
                                    if draft { article.clear(); article.append(draft); }
                                    else { if job { job.skipped++; } continue; }
                                }
                            }
                        }
                    }
                }
                if display != name { put("name", display); }
                if icon.len > 0 { put("inventory_icon", icon); }
                if (icon.len > 0 && contains(icon, ':')) || (icon.len == 0 && contains(article, ':')) {
                    var plain = str(""); format_replaced(plain, if icon.len > 0 { icon[..] } else { article[..] }, ":", "");
                    put("inventory_icon", plain);
                }
            }
            if first_item {
                var display = str(""); var icon = str("");
                // Gem alternatives use their effect-specific names, supplied by the gem projector.
                if !item1_article(titles, identities1, root, build, lang, base, i, id, name, kind, display, article, icon) { if job { job.skipped++; } continue; }
                if display != name { put("name", display); } if icon.len > 0 { put("inventory_icon", icon); }
                let basename = if icon.len > 0 { icon[..] } else { article[..] }; if contains(basename, ':') { var plain = str(""); format_replaced(plain, basename, ":", ""); put("inventory_icon", plain); }
            }
            if first_item || (!first && lua) {
                for field in projected {
                    if lua { lua_field(body, field.key, field.value); }
                    else { prefix(field.key); body.append(field.value); }
                }
            }
            if ordered { body.append(if lua { "}" } else { "\n}}" }); }
            else { body.clear(); body.append(gem_format_fields(projected[..])); }
            if images {
                let visual = reference(base, i, "ItemVisualIdentity");
                let path = text_at(loaded[10], visual, "DDSFile");
                if path.len > 0 {
                    var label = str(name);
                    if mapping { label.clear(); label.append(map_icon(id, name, maps[pos].series)); }
                    let comp = cell_int(loaded[10], visual, loaded[10].column("Composition"), -1);
                    let mode = if mapping || comp < 0 { "composed" }
                        else if comp == 1 { if r.game_id == 1 { "flask1" } else { "flask2" } }
                        else if r.game_id == 1 && (kind == "Active Skill Gem" || kind == "Support Skill Gem") { "composed" }
                        else if r.game_id == 1 { "item1" } else { "item2" };
                    page_review(art, str(filename(label), " inventory icon.dds"), path, "", mode);
                }
            }
            if range_issue.len > 0 { issue(range_issue); }
            if job { add_batch_entry(job, article, body, hold, local); }
            else { F(if (!first || first_item) && file_labels { article[..] } else { name[..] }, kind, id, body[..], hold[..], mapping); }
            found_item = true;
        }
        if terms.len > 0 && !found_item { fail(str("Unknown item: ", terms[n])); }
    }
}

// No record adapters or interim files: the source row is projected directly
// to the same draft body used by the CLI and the exact batch title supplied separately.
fn item_batch(root: u8[:], build: u8[:], lang: u8[:], job: BatchPages&) {
    let empty: const u8[:][] = [];
    let request = WikiRequest { "item", 2, empty, empty, empty, empty, "", true };
    var filter = item_filter("", "batch");
    var art = Drafts { [], [] };
    equipment_rows(root, build, lang, request, false, [], false, art, filter, filter, job) { name, kind, id, body, hold, mapping => };
}
