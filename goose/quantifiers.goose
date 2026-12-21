import std;
import dictionary;

struct StatLookup { name: const u8[:], table: const u8[:], value: const u8[:], index: const u8[:], offset: i64, fallback: const u8[:] }

root struct Quantifiers {
    root:        const u8[:], build: const u8[:], lang: const u8[:], game_id: i64, index: storage::Index&,
    tables:      dictionary<const u8[:], game::Table> = dictionary<const u8[:], game::Table> {},
    rules:       dictionary<const u8[:], StatLookup>  = dictionary<const u8[:], StatLookup> {},
    fields:      game::Column[>..]                    = [], bytes: u8[>..] = [],
    drops:       dictionary<i64, const u8[:]>         = dictionary<i64, const u8[:]> {},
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

fn table(q: Quantifiers&, name: u8[:]) -> game::Table {
    let found = q.tables.get(name);
    if found { return found; }
    var raw: u8[>..] = [];
    let path = item_path(q.game_id, q.lang, name);
    var present = false;
    if !storage::load_checked(q.root, path, q.index, raw, present) {
        if present || q.lang == "English" || !storage::extract(q.root, item_path(q.game_id, "English", name), raw) { fail(str("Cannot read ", path)); }
    }
    let start = q.fields.len;
    q.fields.append(game::schema(q.game_id, q.build, name));
    let t = opened(retain(q.bytes, raw), q.fields[start..], name);
    q.tables.insert(retain(q.bytes, name), t);
    return t;
}

fn drop_classes(q: Quantifiers&) {
    if q.built_drops { return; }
    q.built_drops = true;
    let classes = q.table("ItemClasses"); let stats = q.table("Stats"); let mods = q.table("Mods");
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
}

fn lookup_label(q: Quantifiers&, rule: StatLookup, raw: i64, version: i64, revision: i64) -> u8[>..] {
    if rule.name == "mod_value_to_item_class" && q.game_id == 2 && game::at_least(q.build, "1.0.0.1") {
        q.drop_classes();
        let name = q.drops.get(raw);
        if name { return str(name); }
        return str("&lt;item class ", raw, "&gt;");
    }
    let t = q.table(rule.table);
    var key = raw - rule.offset;
    if key < 0 && (rule.name == "passive_hash" || rule.name == "ultimatum_wager_type_hash") { key += 65536; }
    var row = -1;
    if rule.index == "row" { row = key; }
    else {
        let col = t.column(rule.index);
        for i in t.count {
            let value = t.cells(i, col);
            if value.integer(0) != key { continue; }
            if rule.table == "Affinities" {
                let tier = if rule.name == "medium_affinity" { "Medium" } else if rule.name == "lesser_affinity" { "Lesser" } else { "Greater" };
                let tiers = q.table("AffinityTiers");
                if text_at(tiers, reference(t, i, "AffinityTier"), "Id") != tier { continue; }
            }
            if rule.table == "AlternateTreeVersionKeystones" && (reference(t, i, "Version") != version || integer_at(t, i, "InternalVersion") != revision) { continue; }
            if row >= 0 { fail(str(rule.name, ": ambiguous ", rule.table, " lookup")); }
            row = i;
        }
    }
    if row < 0 || row >= t.count {
        if rule.table == "Affinities" || rule.table == "IndexableMonsterMods" { fail(str(rule.name, ": unknown choice ", key)); }
        if rule.fallback.len != 0 { return str(rule.fallback); }
        fail(str(rule.name, ": no ", rule.table, " entry for ", key));
    }
    if rule.table == "IndexableMonsterMods" {
        let mods = q.table("Mods");
        let index = integer_at(t, row, rule.value);
        let name = text_at(mods, index, "Name");
        if name == "TBD" { return text_at(mods, index, "Id"); }
        return name;
    }
    if rule.table == "PassiveJewelRadii" {
        let strings = q.table("ClientStrings");
        return text_at(strings, reference(t, row, rule.value), "Text");
    }
    if rule.table == "ConquerorsCurrencyTypes" {
        let base = q.table("BaseItemTypes");
        return text_at(base, reference(t, row, rule.value), "Name");
    }
    if rule.table == "SkillGemsForUniqueStat" {
        let gems = q.table("SkillGems"); let base = q.table("BaseItemTypes");
        let refs = list_at(t, row, rule.value);
        var out: u8[>..] = [];
        for i in refs.count {
            if i > 0 { out.append(" and "); }
            out.append(text_at(base, reference(gems, refs.integer(i), "BaseItemType"), "Name"));
        }
        return out;
    }
    return text_at(t, row, rule.value);
}

fn lookup_slots(q: Quantifiers&, modifiers: u8[:], low: i64[:], high: i64[:], labels: game::StatLabel[>..]&, bytes: u8[>..]&, numeric: u8[>..]&) {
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
            if i >= tokens.len { fail(str("Expected position for ", name)); }
            let pos, ok = parse_int(tokens[i]); i++;
            if !ok || pos < 1 || pos > low.len { fail(str("Invalid stat position for ", name)); }
            slots[j] = pos - 1;
            if low[pos - 1] != high[pos - 1] { ranged = true; }
        }
        // Indexable gem descriptions carry a second, unused position.
        while i < tokens.len && (all(tokens[i]) { digit(it) }) { i++; }
        let pos = slots[0];
        if count == 3 && ranged { labels.push(game::StatLabel { pos, lookup.fallback }); continue; }
        let a = q.lookup_label(lookup, low[pos], low[slots[1]], low[slots[2]]);
        if !ranged { labels.push(game::StatLabel { pos, retain(bytes, a) }); continue; }
        let b = q.lookup_label(lookup, high[pos], high[slots[1]], high[slots[2]]);
        let choice = lookup.table == "Affinities" || lookup.table == "IndexableMonsterMods";
        if !choice && a == b { labels.push(game::StatLabel { pos, retain(bytes, a) }); }
        else if lookup.fallback.len > 0 { labels.push(game::StatLabel { pos, lookup.fallback }); }
        else { labels.push(game::StatLabel { pos, retain(bytes, str("(", a, "-", b, ")")) }); }
    }
}
