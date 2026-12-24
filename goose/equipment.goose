import std;
import regex;
import dictionary;

fn item_path(id: i64, lang: u8[:], table: u8[:]) -> u8[>..] {
    return str(if id == 1 { "Data/" } else { "Data/Balance/" }, if lang == "English" { "" } else { lang }, if lang == "English" { "" } else { "/" }, table, ".datc64");
}

fn comma(out: u8[>..]&, value: u8[:]) {
    if value.len == 0 { return; }
    if out.len > 0 { out.append(", "); }
    out.append(value);
}

struct Definition { parent: const u8[:], tags: const u8[:], rarities: const u8[:], help: const u8[:] }
root struct Definitions { bytes: u8[>..], cache: dictionary<const u8[:], Definition> }
fn retain(bytes: u8[>..]&, value: u8[:]) -> const u8[:] {
    let at = bytes.len;
    bytes.append(value);
    return bytes[at..];
}
fn inherit_item(root: u8[:], base: u8[:], defs: Definitions&, tags: u8[>..]&, rarities: u8[>..]&, help: u8[>..]&) {
    var current = str(base);
    for depth in 32 {
        if current == "nothing" || current.len == 0 { return; }
        if !storage::safe(current) { fail("Invalid item definition path."); }
        if !defs.cache.contains(current) {
            var bytes: u8[>..] = [];
            let path = str(current, ".it");
            var index = storage::Index {};
            if !storage::index_data(root, [path[..]], index) { fail(str("Cannot read item definition index: ", current)); }
            var present = false;
            if !storage::load_checked(root, path, index, bytes, present) {
                if !present && depth == 0 { return; }
                fail(str("Missing item definition: ", current));
            }
            if bytes.len < 2 || bytes.len % 2 != 0 { fail("Invalid item definition."); }
            bytes.push(0); bytes.push(0);
            var pos = if bytes[0] == 255 && bytes[1] == 254 { 2 } else { 0 };
            let text, ok = game::utf16(bytes, pos, false);
            if !ok { fail("Invalid UTF-16 item definition."); }
            var own_tags:    u8[>..]     = [];
            var mods:        u8[>..]     = [];
            var parent:      const u8[:] = text[..0];
            var description: const u8[:] = text[..0];
            for line in split(text, '\n') {
                if trim(line) == "client" { break; }
                let parts = split(line, '"');
                if parts.len < 3 { continue; }
                let key = trim(parts[0]);
                if key == "extends" { parent = parts[1]; }
                if key == "description_text =" { description = parts[1]; }
                if key == "tag =" { comma(own_tags, parts[1]); }
                if key == "enable_rarity =" { comma(mods, parts[1]); }
            }
            let d = Definition { retain(defs.bytes, parent), retain(defs.bytes, own_tags), retain(defs.bytes, mods), retain(defs.bytes, description) };
            defs.cache.insert(retain(defs.bytes, current), d);
        }
        let d = defs.cache.get(current);
        guard d else { return; }
        comma(tags, d.tags); comma(rarities, d.rarities);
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
    equipment_rows(root, build, lang, r, lua, maps, images, art, name_filter, id_filter) { name, kind, id, body, hold, mapping =>
        let stem = str(if mapping { "map_" } else { "item_" }, if mapping { filename(map_label(id, name)) } else { filename(name) });
        let label = str(stem, if lua { ".lua" } else { ".txt" });
        if hold.len > 0 { page_review(out, label, body, hold, str(stem, ".txt")); }
        else { page(out, label, body); }
    };
}

fn equipment_rows<F>(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, lua: bool, maps: MapItem[:], images: bool, art: Drafts&, name_filter: ItemFilter&, id_filter: ItemFilter&) {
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
    var mod_data: u8[>..] = [];
    let mod_columns = game::schema(r.game_id, build, "Mods");
    var checked_skills = first;
    let inherent_classes = split(embed_file("data/inherent-classes.tsv"), '\t');
    var defs = Definitions { [], dictionary<const u8[:], Definition> {} };
    let mapping = maps.len > 0;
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
            if name.len == 0 || find(name, "[DNT") >= 0 { continue; }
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
            if name.len == 0 || find(name, "[DNT") >= 0 { continue; }
            if !name_filter.accepts(name) { continue; }
            if !mapping && r.names.len > 0 && name != terms[n] { continue; }
            let id = field_text(base, i, id_col);
            if r.ids.len > 0 && id != terms[n] { continue; }
            if !id_filter.accepts(id) { continue; }
            let kind = field_text(classes, cls, class_id);
            if first && !mapping && excluded_item(kind, id, false, excluded, patterns) { continue; }
            if !first && excluded_item(kind, id, linked(base, i, domain) == 1, excluded, patterns) { continue; }
            // Only a selected class with the inherent-skill component needs
            // this bundle. Missing indexed data cannot be treated as no skills.
            if !checked_skills && (any(inherent_classes) { cls => cls == kind }) {
                checked_skills = true;
                let candidates = game::candidates("ItemInherentSkills.dat", "ItemInherentSkills.dat64", 2, lang);
                var index = storage::Index {};
                if !storage::index_data(root, candidates, index) { fail(str("Cannot read skill index for ", name)); }
                for path in candidates {
                    var bytes: u8[>..] = [];
                    var present = false;
                    if storage::load_checked(root, path, index, bytes, present) {
                        let columns = game::schema(2, build, "ItemInherentSkills");
                        if game::open_dat(bytes, columns, 8).width == 0 { fail(str("Invalid ", path, " for ", name)); }
                        break;
                    }
                    if present {
                        let bundle = index.bundle_name(index.bundle_number(path));
                        fail(str("Cannot read ", path, " for ", name, if bundle.len > 0 { str(" from ", bundle, ".bundle.bin") } else { str("") }));
                    }
                }
            }
            var body = str(if lua { "return {\n" } else { "{{Item" });
            let ordered = first || lua;
            fn prefix(key: u8[:]) {
                format(body, "\n|", key);
                if first { for k in max(0, 39 - key.len) { body.push(' '); } }
                body.append(" = ");
            }
            fn put(key: u8[:], value: u8[:]) {
                if lua { lua_field(body, key, value); }
                else { prefix(key); body.append(value); }
            }
            fn number(label: u8[:], value: i64, scale: i64 = 1) {
                if value <= 0 && label != "movement_speed" && label != "block" { return; }
                if value == 0 && label == "movement_speed" { return; }
                if lua { format(body, "    [\"", label, "\"] = \""); }
                else { prefix(label); }
                game::append_equipment_number(body, value, scale);
                if lua { body.append("\",\n"); }
            }
            if ordered { put("rarity_id", "normal"); }
            put("name", name);
            put("class_id", kind);
            if !ordered { put("rarity_id", "normal"); put("metadata_id", id); }
            number("size_x", linked(base, i, base.column("Width")));
            number("size_y", linked(base, i, base.column("Height")));
            var labels: u8[>..] = []; var rarities: u8[>..] = [];
            let refs, ok = base.list(i, base.column(if first { "TagsKeys" } else { "Tags" }));
            if !ok { fail("Invalid item tags."); }
            for k in refs.count { comma(labels, field_text(tags, refs.integer(k), tags.column("Id"))); }
            var help: u8[>..] = [];
            let parent = field_text(base, i, base.column("InheritsFrom"));
            if parent.len > 0 && (file_exists(str(root, "/", parent, ".it")) || starts_with(parent, "Metadata/")) { inherit_item(root, parent, defs, labels, rarities, help); }
            fn description() {
                if help.len == 0 { return; }
                if !help_text.contains(help) {
                    if client_data.len == 0 {
                        var source: u8[>..] = [];
                        if !storage::extract(root, item_path(r.game_id, lang, "ClientStrings"), source) { fail("Cannot read ClientStrings."); }
                        client_data.append(source);
                    }
                    let clients = opened(client_data, client_columns, "ClientStrings");
                    let key = clients.column("Id");
                    for row in clients.count {
                        if field_text(clients, row, key) != help { continue; }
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
                        help_text.insert(retain(data, help), retain(data, text)); break;
                    }
                }
                let value = help_text.get(help);
                if value { put("help_text", value); }
            }
            fn flavour() {
                let f = linked(base, i, base.column(if first { "FlavourTextKey" } else { "FlavourText" }));
                if f >= 0 { put("flavour_text", game::flavour_text(field_text(flavours, f, flavours.column("Text")))); }
            }
            fn implicit_fields() {
                let mods, valid = base.list(i, implicit_col);
                if !valid { fail("Invalid implicit modifier list."); }
                if mods.count > 0 {
                    if mod_data.len == 0 {
                        var raw: u8[>..] = [];
                        if !storage::extract(root, item_path(r.game_id, "English", "Mods"), raw) { fail("Cannot read Mods."); }
                        mod_data.append(raw);
                    }
                    let modifiers = opened(mod_data, mod_columns, "Mods");
                    let key = modifiers.column("Id");
                    for j in mods.count { put(str("implicit", j + 1), field_text(modifiers, mods.integer(j), key)); }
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
            number("drop_level", level);
            if ordered {
                if rarities.len > 0 { put("drop_rarities_ids", rarities); }
                put("tags", labels);
                put("metadata_id", id);
                description();
                implicit_fields();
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
            if p.weapon >= 0 || p.armour >= 0 || p.req >= 0 || p.flask >= 0 { number("required_level", level); }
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
                if lua { number("critical_strike_chance", crit, 100); }
                if speed > 0 { number("attack_speed", speed, 100); }
                if !lua { number("critical_strike_chance", crit, 100); }
            }
            fn recovery() {
                if p.flask < 0 { return; }
                let duration = linked(flasks, p.flask, flasks.column("RecoveryTime"));
                if !ordered { number("flask_duration", duration, 10); }
                number("flask_life", linked(flasks, p.flask, flasks.column("LifePerUse")));
                number("flask_mana", linked(flasks, p.flask, flasks.column("ManaPerUse")));
                if ordered { number("flask_duration", duration, 10); }
            }
            if ordered { recovery(); } else { description(); }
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
            if p.weapon >= 0 {
                let low = game::weapon_numeric_value(weapon, p.weapon, 0);
                let high = game::weapon_numeric_value(weapon, p.weapon, 1);
                let reach = linked(weapon, p.weapon, weapon.column("RangeMax"));
                if lua { number("physical_damage_min", low); }
                number("physical_damage_max", high);
                if !lua { number("physical_damage_min", low); }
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
            body.append(if lua { "}" } else { "\n}}" });
            if images {
                let visual = reference(base, i, "ItemVisualIdentity");
                let path = text_at(loaded[10], visual, "DDSFile");
                if path.len > 0 {
                    var label = str(name);
                    if mapping { label.clear(); label.append(map_icon(id, name, maps[pos].series)); }
                    page(art, str(filename(label), " inventory icon.dds"), dds(root, path));
                }
            }
            if range_issue.len > 0 { issue(range_issue); }
            F(name, kind, id, body[..], hold[..], mapping);
            found_item = true;
        }
        if terms.len > 0 && !found_item { fail(str("Unknown item: ", terms[n])); }
    }
}
