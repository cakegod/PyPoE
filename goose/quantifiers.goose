import std;
import dictionary;

struct StatLookup { name: const u8[:], table: const u8[:], value: const u8[:], index: const u8[:], offset: i64, fallback: const u8[:] }

struct ChoiceSpan { start: i64 = 0, count: i64 = 0 }

root struct Quantifiers {
    root:        const u8[:], build: const u8[:], lang: const u8[:], game_id: i64, index: storage::Index&,
    tables:      dictionary<const u8[:], game::Table> = dictionary<const u8[:], game::Table> {},
    rules:       dictionary<const u8[:], StatLookup>  = dictionary<const u8[:], StatLookup> {},
    fields:      game::Column[>..]                    = [], bytes: u8[>..] = [],
    drops:       dictionary<i64, const u8[:]>         = dictionary<i64, const u8[:]> {},
    choices:     ChoiceSpan[4]                        = [ChoiceSpan {}; 4],
    choice_text: const u8[:][>..]                     = [],
    built_drops: bool                                 = false,
}

fn register(q: Quantifiers&, paths: const u8[:][>..]&) {
    for row in split(embed_file("game/data/stat_lookups.tsv"), '\n') {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        let fallback = if fields.len > 5 { fields[5] } else { "" };
        let rule = StatLookup { fields[0], fields[1], fields[2], fields[3], if fields[4] == "1" { 1 } else { 0 }, fallback };
        q.rules.insert(fields[0], rule);
        if !q.tables.contains(rule.table) { paths.push(retain(q.bytes, item_path(q.game_id, q.lang, rule.table))); }
    }
    for table in ["BaseItemTypes", "SkillGems", "ClientStrings", "AffinityTiers", "Stats"] {
        if !q.tables.contains(table) { paths.push(retain(q.bytes, item_path(q.game_id, q.lang, table))); }
    }
}

fn table(q: Quantifiers&, name: u8[:], err: u8[>..]&) -> game::Table {
    let bad = game::Table { "", q.fields[..0], 8, 0, 0, 0 };
    if err.len > 0 { return bad; }
    let found = q.tables.get(name);
    if found { return found; }
    var raw: u8[>..] = [];
    let path = item_path(q.game_id, q.lang, name);
    var present = false;
    if !storage::load_checked(q.root, path, q.index, raw, present) {
        if present || q.lang == "English" || !storage::extract(q.root, item_path(q.game_id, "English", name), raw) {
            format(err, "Cannot read ", path); return bad;
        }
    }
    let fields = game::schema(q.game_id, q.build, name);
    let parsed = game::open_dat(raw, fields, 8);
    if parsed.width == 0 {
        format(err, "Unexpected DAT layout for ", name, ". Check --patch and the local game files."); return bad;
    }
    let start = q.fields.len;
    q.fields.append(fields);
    let t = game::Table { retain(q.bytes, raw), q.fields[start..], 8, parsed.count, parsed.width, parsed.base };
    q.tables.insert(retain(q.bytes, name), t);
    return t;
}

fn drop_classes(q: Quantifiers&, err: u8[>..]&) {
    if q.built_drops { return; }
    let classes = q.table("ItemClasses", err); let stats = q.table("Stats", err); let mods = q.table("Mods", err);
    if err.len > 0 { return; }
    let id = mods.column("Id");
    for i in mods.count {
        let key = field_text(mods, i, id);
        if !starts_with(key, "DarkshrineDrop") { continue; }
        let count, kind, ok = split_once(key["DarkshrineDrop".len..], "Rare");
        if !ok || count.len == 0 || !(all(count) { digit(it) }) { continue; }
        var end = kind.len;
        while end > 0 && kind[end - 1] == '_' { end--; }
        let token = kind[..end];
        let n = integer_at(mods, i, "Stat2Min");
        if n != integer_at(mods, i, "Stat2Max") { continue; }
        let stat = reference(mods, i, "Stat2");
        if stat < 0 || text_at(stats, stat, "Id") != "unique_map_boss_class_of_rare_items_to_drop" { continue; }
        var label: u8[>..] = [];
        for j in classes.count {
            let name = text_at(classes, j, "Name");
            var compact: u8[>..] = [];
            format_replaced(compact, name, " ", "");
            var class_id: u8[>..] = [];
            format_replaced(class_id, text_at(classes, j, "Id"), " ", "");
            if compact == token || class_id == token { label.clear(); label.append(name); }
        }
        if label.len == 0 {
            for c, j in token { if j > 0 && c >= 'A' && c <= 'Z' { label.push(' '); } label.push(c); }
        }
        let previous = q.drops.get(n);
        if previous && previous != label { fail(str("Conflicting drop classes for ", n)); }
        q.drops.insert(n, retain(q.bytes, label));
    }
    q.built_drops = true;
}

fn choice_family(name: u8[:]) -> i64 {
    for key, i in ["lesser_affinity", "medium_affinity", "greater_affinity", "headhunter_indexable_monster_mod_name"] {
        if key == name { return i; }
    }
    return -1;
}

fn build_choices(q: Quantifiers&, rule: StatLookup, family: i64) -> u8[>..] {
    var err: u8[>..] = [];
    // Preserve client rows and validate the entire family before serving any
    // of its names. Only the requested tier gets a retained index.
    let monster = family == 3;
    let table = q.table(rule.table, err);
    // An empty family cannot reference any table rows.
    let source = if table.count == 0 { table } else { q.table(if monster { "Mods" } else { "AffinityTiers" }, err) };
    if err.len > 0 { return err; }
    let tier = ["Lesser", "Medium", "Greater", ""][family];
    let refs = table.column(if monster { "ModsRow" } else { "AffinityTier" });
    let ids = table.column(rule.index);
    let label = table.column(rule.value);
    let names = source.column("Name");
    let keys = source.column("Id");
    var scratch: u8[>..] = [];
    var sparse = dictionary<i64, const u8[:]> {};
    for row in table.count {
        var name: u8[>..] = [];
        if monster {
            let cell = table.cells(row, refs);
            if cell.missing(0) { return str("ModsRow value is not an integer"); }
            let ref = cell.integer(0);
            if ref < 0 || ref >= source.count { return str("Unknown monster modifier row ", ref); }
            let display = field_text(source, ref, names);
            if display == "TBD" { name.append(field_text(source, ref, keys)); }
            else { name.append(display); }
        } else {
            if field_text(source, linked(table, row, refs), keys) != tier { continue; }
            name.append(field_text(table, row, label));
        }
        let cell = table.cells(row, ids);
        if cell.missing(0) { return str(rule.index, " value is not an integer"); }
        let index = cell.integer(0);
        if name.len == 0 || !sparse.insert(index, retain(scratch, name)) {
            return str(rule.name, ": missing or duplicate choice ", index);
        }
    }
    var ordered: const u8[:][>..] = [];
    for i in 1..sparse.count + 1 {
        let name = sparse.get(i);
        guard name else { return str(rule.name, ": incomplete choice index"); }
        ordered.push(name);
    }
    let start = q.choice_text.len;
    for name in ordered { q.choice_text.push(retain(q.bytes, name)); }
    // A negative count is a built but empty family, distinct from not built.
    q.choices[family] = ChoiceSpan { start, if sparse.count > 0 { sparse.count } else { -1 } };
    return [];
}

fn lookup_label(q: Quantifiers&, rule: StatLookup, raw: i64, version: i64, revision: i64) -> u8[>..], bool {
    var err: u8[>..] = [];
    if rule.name == "mod_value_to_item_class" && q.game_id == 2 && game::at_least(q.build, "1.0.0.1") {
        q.drop_classes(err);
        if err.len > 0 { return err, false; }
        let name = q.drops.get(raw);
        if name { return str(name), true; }
        return str("&lt;item class ", raw, "&gt;"), true;
    }
    let t = q.table(rule.table, err);
    if err.len > 0 { return err, false; }
    var key = raw - rule.offset;
    if key < 0 && (rule.name == "passive_hash" || rule.name == "ultimatum_wager_type_hash") { key += 65536; }
    var row = -1;
    if rule.index == "row" { row = key; }
    else {
        let col = t.column(rule.index);
        for i in t.count {
            let value = t.cells(i, col);
            if value.integer(0) != key { continue; }
            if rule.table == "AlternateTreeVersionKeystones" && (reference(t, i, "Version") != version || integer_at(t, i, "InternalVersion") != revision) { continue; }
            if row >= 0 { return str(rule.name, ": ambiguous ", rule.table, " lookup"), false; }
            row = i;
        }
    }
    if row < 0 || row >= t.count {
        if rule.fallback.len != 0 { return str(rule.fallback), true; }
        return str(rule.name, ": no ", rule.table, " entry for ", key), false;
    }
    if rule.table == "PassiveJewelRadii" {
        let strings = q.table("ClientStrings", err);
        if err.len > 0 { return err, false; }
        return text_at(strings, reference(t, row, rule.value), "Text"), true;
    }
    if rule.table == "ConquerorsCurrencyTypes" {
        let base = q.table("BaseItemTypes", err);
        if err.len > 0 { return err, false; }
        return text_at(base, reference(t, row, rule.value), "Name"), true;
    }
    if rule.table == "SkillGemsForUniqueStat" {
        let gems = q.table("SkillGems", err); let base = q.table("BaseItemTypes", err);
        if err.len > 0 { return err, false; }
        let refs = list_at(t, row, rule.value);
        var out: u8[>..] = [];
        for i in refs.count {
            if i > 0 { out.append(" and "); }
            out.append(text_at(base, reference(gems, refs.integer(i), "BaseItemType"), "Name"));
        }
        return out, true;
    }
    return text_at(t, row, rule.value), true;
}

// Empty result means success. On error the caller discards the scratch buffers.
fn lookup_slots(q: Quantifiers&, modifiers: u8[:], low: i64[:], high: i64[:], labels: game::StatLabel[>..]&, bytes: u8[>..]&, numeric: u8[>..]&) -> u8[>..] {
    if low.len != high.len { return str("Mismatched stat range lengths"); }
    let tokens = words(modifiers);
    var i = 0;
    while i < tokens.len {
        let name = tokens[i]; i++;
        let lookup = q.rules.get(name);
        guard lookup else {
            if numeric.len > 0 { numeric.push(' '); }
            numeric.append(name); continue;
        }
        let count = if name == "alternate_tree_version_keystone" { 3 } else { 1 };
        var slots = [0, 0, 0];
        var ranged = false;
        for j in count {
            if i >= tokens.len { return str("Expected position for ", name); }
            let pos, ok = parse_int(tokens[i]); i++;
            if !ok || pos < 1 || pos > low.len { return str("Invalid stat position for ", name); }
            slots[j] = pos - 1;
            if low[pos - 1] != high[pos - 1] { ranged = true; }
        }
        // Indexable gem descriptions carry a second, unused position.
        while i < tokens.len && (all(tokens[i]) { digit(it) }) { i++; }
        let pos = slots[0];
        let family = choice_family(name);
        if family >= 0 {
            if q.choices[family].count == 0 {
                let error = q.build_choices(lookup, family);
                if error.len > 0 { return error; }
            }
            let span = q.choices[family];
            for id in [low[pos], high[pos]] {
                if id < 1 || id > span.count { return str(name, ": unknown choice ", id); }
            }
            let label = if ranged { lookup.fallback } else { q.choice_text[span.start + low[pos] - 1] };
            labels.push(game::StatLabel { pos, label });
            continue;
        }
        if count == 3 && ranged { labels.push(game::StatLabel { pos, lookup.fallback }); continue; }
        let a, ok = q.lookup_label(lookup, low[pos], low[slots[1]], low[slots[2]]);
        if !ok { return a; }
        if !ranged { labels.push(game::StatLabel { pos, retain(bytes, a) }); continue; }
        let b, valid = q.lookup_label(lookup, high[pos], high[slots[1]], high[slots[2]]);
        if !valid { return b; }
        if a == b { labels.push(game::StatLabel { pos, retain(bytes, a) }); }
        else if lookup.fallback.len > 0 { labels.push(game::StatLabel { pos, lookup.fallback }); }
        else { labels.push(game::StatLabel { pos, retain(bytes, str("(", a, "-", b, ")")) }); }
    }
    return [];
}
