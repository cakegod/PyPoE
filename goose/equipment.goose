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

struct Definition { parent: const u8[:], tags: const u8[:], rarities: const u8[:] }
root struct Definitions { bytes: u8[>..], cache: dictionary<const u8[:], Definition> }
fn retain(bytes: u8[>..]&, value: u8[:]) -> const u8[:] {
    let at = bytes.len;
    bytes.append(value);
    return bytes[at..];
}
fn inherit_item(root: u8[:], base: u8[:], defs: Definitions&, tags: u8[>..]&, rarities: u8[>..]&) {
    var current = str(base);
    for depth in 32 {
        if current == "nothing" || current.len == 0 { return; }
        if !storage::safe(current) { fail("Invalid item definition path."); }
        if !defs.cache.contains(current) {
            var bytes: u8[>..] = [];
            if !storage::extract(root, str(current, ".it"), bytes) { fail(str("Missing item definition: ", current)); }
            if bytes.len < 2 || bytes.len % 2 != 0 { fail("Invalid item definition."); }
            bytes.push(0); bytes.push(0);
            var pos = if bytes[0] == 255 && bytes[1] == 254 { 2 } else { 0 };
            let text, ok = game::utf16(bytes, pos, false);
            if !ok { fail("Invalid UTF-16 item definition."); }
            var own_tags: u8[>..]     = [];
            var mods:     u8[>..]     = [];
            var parent:   const u8[:] = text[..0];
            for line in split(text, '\n') {
                let parts = split(line, '"');
                if parts.len < 3 { continue; }
                let key = trim(parts[0]);
                if key == "extends" { parent = parts[1]; }
                if key == "tag =" { comma(own_tags, parts[1]); }
                if key == "enable_rarity =" { comma(mods, parts[1]); }
            }
            let d = Definition { retain(defs.bytes, parent), retain(defs.bytes, own_tags), retain(defs.bytes, mods) };
            defs.cache.insert(retain(defs.bytes, current), d);
        }
        let d = defs.cache.get(current);
        guard d else { return; }
        comma(tags, d.tags); comma(rarities, d.rarities);
        current.clear(); current.append(d.parent);
    }
    fail("Item definition inheritance cycle or too many parents.");
}

fn flavour_text(raw: u8[:]) -> u8[>..] {
    var text: u8[>..] = [];
    var depth = 0;
    var at = 0;
    while at < raw.len {
        if raw[at] == '<' {
            let end = find(raw[at..], ">{");
            if end > 0 && !contains(raw[at + 1..at + end], '<') { depth++; at += end + 2; continue; }
        }
        if raw[at] == '}' && depth > 0 { depth--; }
        else if raw[at] == '\n' { text.append("<br>"); }
        else if raw[at] != '\r' { text.push(raw[at]); }
        at++;
    }
    return text;
}

struct Parts { req: i64 = -1, weapon: i64 = -1, shield: i64 = -1, armour: i64 = -1 }
fn equipment(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, lua: bool, out: Drafts&) {
    let first = r.game_id == 1;
    let requirements = if first { "ComponentAttributeRequirements" } else { "AttributeRequirements" };
    let tables: const u8[:][] = ["BaseItemTypes", "ItemClasses", requirements, "WeaponTypes", "ShieldTypes", "ArmourTypes", "FlavourText", "Tags"];
    var paths: u8[][>..] = [];
    for table in tables { paths.push(item_path(r.game_id, lang, table)); }
    if lang != "English" { for table in tables { paths.push(item_path(r.game_id, "English", table)); } }
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index, tables.len) { fail("Cannot read item index."); }
    var data:   u8[>..]           = [];
    var fields: game::Column[>..] = [];
    var loaded: game::Table[>..]  = [];
    for table, j in tables {
        let start = fields.len;
        fields.append(game::schema(r.game_id, build, table));
        let cols = fields[start..];
        var raw: u8[>..] = [];
        var present = false;
        var ok = storage::load_checked(root, item_path(r.game_id, lang, table), index, raw, present);
        if !ok && !present && lang != "English" { ok = storage::load_checked(root, item_path(r.game_id, "English", table), index, raw, present); }
        if !ok && (present || j < 2) { fail(str("Cannot read ", table)); }
        if !ok { loaded.push(game::Table { "", cols, 8, 0, 0, 0 }); continue; }
        loaded.push(opened(retain(data, raw), cols, table));
    }
    let base = loaded[0]; let classes = loaded[1]; let req = loaded[2]; let weapon = loaded[3]; let shield = loaded[4]; let armour = loaded[5]; let flavours = loaded[6]; let tags = loaded[7];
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
    var error: u8[>..] = [];
    let anchored = starts_with(r.filter, "^");
    let suffix = ends_with(r.filter, "$") && !ends_with(r.filter, "\\$");
    let start_at = if anchored { 1 } else { 0 };
    let end_at = if suffix { r.filter.len - 1 } else { r.filter.len };
    let pattern = regex::compile(r.filter[start_at..end_at], error);
    if error.len > 0 { fail(error); }
    var parts: Parts[>..] = [];
    var ids = dictionary<const u8[:], i64> {};
    for i in base.count {
        parts.push(Parts {});
        if first { ids.insert(retain(data, field_text(base, i, id_col)), i); }
    }
    for j in 4 {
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
            if j == 0 { parts[row].req = k; }
            if j == 1 { parts[row].weapon = k; }
            if j == 2 { parts[row].shield = k; }
            if j == 3 { parts[row].armour = k; }
        }
    }
    var excluded = dictionary<const u8[:], bool> {};
    var compiled: regex::Regex[>..] = [];
    var patterns = dictionary<const u8[:], regex::Regex?> {};
    if !first { exclusions(excluded, compiled, patterns, false); }
    let domain = base.column("ModDomain");
    let implicit_col = base.column(if first { "Implicit_ModsKeys" } else { "Implicit_Mods" });
    var mod_data: u8[>..] = [];
    let mod_columns = game::schema(r.game_id, build, "Mods");
    var defs = Definitions { [], dictionary<const u8[:], Definition> {} };
    let terms = if r.ids.len > 0 { r.ids } else { r.names };
    for n in max(1, terms.len) {
        let before = out.pages.len;
        for i in base.count {
            let cls = linked(base, i, class_col);
            if cls < 0 || cls >= classes.count || !allowed[cls] { continue; }
            let name = field_text(base, i, name_col);
            if name.len == 0 || find(name, "[DNT") >= 0 { continue; }
            if r.filter.len > 0 {
                let a, b = regex::find(pattern, name);
                if a < 0 || (anchored && a != 0) || (suffix && b != name.len) { continue; }
            }
            if r.names.len > 0 && name != terms[n] { continue; }
            let id = field_text(base, i, id_col);
            if r.ids.len > 0 && id != terms[n] { continue; }
            let kind = field_text(classes, cls, class_id);
            if !first && excluded_item(kind, id, linked(base, i, domain) == 1, excluded, patterns) { continue; }
            var body = str(if lua { "return {\n" } else { "{{Item" });
            fn put(key: u8[:], value: u8[:]) {
                if lua { lua_field(body, key, value); }
                else { format(body, "\n|", key, " = ", value); }
            }
            fn number(label: u8[:], value: i64, scale: i64 = 1) {
                if value <= 0 && label != "movement_speed" && label != "block" { return; }
                if value == 0 && label == "movement_speed" { return; }
                if lua { format(body, "    [\"", label, "\"] = \""); }
                else { format(body, "\n|", label, " = "); }
                if value < 0 { body.push('-'); }
                let n = abs(value);
                format(body, n / scale);
                if n % scale != 0 { body.push('.'); }
                var place = scale;
                while n % place != 0 { place /= 10; body.push(('0' + n / place % 10) as u8); }
                if lua { body.append("\",\n"); }
            }
            if lua { put("rarity_id", "normal"); }
            put("name", name);
            put("class_id", kind);
            if !lua { put("rarity_id", "normal"); put("metadata_id", id); }
            number("size_x", linked(base, i, base.column("Width")));
            number("size_y", linked(base, i, base.column("Height")));
            var labels: u8[>..] = []; var rarities: u8[>..] = [];
            let refs, ok = base.list(i, base.column(if first { "TagsKeys" } else { "Tags" }));
            if !ok { fail("Invalid item tags."); }
            for k in refs.count { comma(labels, field_text(tags, refs.integer(k), tags.column("Id"))); }
            let parent = field_text(base, i, base.column("InheritsFrom"));
            if parent.len > 0 && (file_exists(str(root, "/", parent, ".it")) || starts_with(parent, "Metadata/")) { inherit_item(root, parent, defs, labels, rarities); }
            fn flavour() {
                let f = linked(base, i, base.column(if first { "FlavourTextKey" } else { "FlavourText" }));
                if f >= 0 { put("flavour_text", flavour_text(field_text(flavours, f, flavours.column("Text")))); }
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
            if lua { flavour(); }
            else if labels.len > 0 { put("tags", labels); }
            let level = linked(base, i, base.column("DropLevel"));
            number("drop_level", level);
            if lua {
                if rarities.len > 0 { put("drop_rarities_ids", rarities); }
                put("tags", labels);
                put("metadata_id", id);
                implicit_fields();
            }
            let p = parts[i];
            if p.weapon >= 0 || p.armour >= 0 || p.req >= 0 { number("required_level", level); }
            if p.req >= 0 {
                number("required_strength", linked(req, p.req, req.column("ReqStr")));
                number("required_dexterity", linked(req, p.req, req.column("ReqDex")));
                number("required_intelligence", linked(req, p.req, req.column("ReqInt")));
            }
            if p.armour >= 0 {
                for key, j in ["Armour", "Evasion", "EnergyShield", "Ward"] {
                    if !first && j == 3 { continue; }
                    let label = ["armour", "evasion", "energy_shield", "ward"][j];
                    for suffix in ["Min", "Max"] {
                        let col = armour.column(str(key, if first { suffix } else { "" }));
                        number(str(label, "_", folded(suffix)), linked(armour, p.armour, col));
                    }
                }
                number("movement_speed", linked(armour, p.armour, armour.column("IncreasedMovementSpeed")), if first { 1 } else { 100 });
            }
            if p.shield >= 0 { number("block", linked(shield, p.shield, shield.column("Block"))); }
            if p.weapon >= 0 {
                let speed = linked(weapon, p.weapon, weapon.column("Speed"));
                let crit = linked(weapon, p.weapon, weapon.column(if first { "Critical" } else { "CritChance" }));
                if lua { number("critical_strike_chance", crit, 100); }
                if speed > 0 { number("attack_speed", (100000 + speed / 2) / speed, 100); }
                if !lua { number("critical_strike_chance", crit, 100); }
            }
            if !lua {
                if rarities.len > 0 { put("drop_rarities_ids", rarities); }
                implicit_fields();
                flavour();
            }
            if p.weapon >= 0 {
                let low = linked(weapon, p.weapon, weapon.column("DamageMin"));
                let high = linked(weapon, p.weapon, weapon.column("DamageMax"));
                let reach = linked(weapon, p.weapon, weapon.column("RangeMax"));
                if lua { number("physical_damage_min", low); }
                number("physical_damage_max", high);
                if !lua { number("physical_damage_min", low); }
                if lua { number("weapon_range", reach, 10); }
                if !first { number("reload_time", linked(weapon, p.weapon, weapon.column("ReloadTime")), 1000); }
                if !lua { number("weapon_range", reach, 10); }
            }
            body.append(if lua { "}" } else { "\n}}" });
            page(out, str("item_", filename(name), if lua { ".lua" } else { ".txt" }), body);
        }
        if terms.len > 0 && out.pages.len == before { fail(str("Unknown item: ", terms[n])); }
    }
}
