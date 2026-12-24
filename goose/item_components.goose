import std;
import dictionary;
import gems from "./gems";

// Preserve insertion order for Lua while allowing a class-specific component
// to replace inherited values. The shared wikitext formatter sorts once.
fn set_item_field(fields: GemField[>..]&, bytes: u8[>..]&, key: u8[:], value: u8[:]) {
    for &entry in fields {
        if entry.key == key { entry.value = retain(bytes, value); return; }
    }
    fields.push(GemField { retain(bytes, key), retain(bytes, value) });
}

// Secondary DAT relations are row-indexed once, and only for selected PoE2 item classes.
root struct ItemComponents {
    bytes:    u8[>..]              = [], columns: game::Column[>..] = [], tables: game::Table[>..] = [],
    currency: dictionary<i64, i64> = dictionary<i64, i64> {},
    quest:    dictionary<i64, i64> = dictionary<i64, i64> {},
    spirit:   dictionary<i64, i64> = dictionary<i64, i64> {},
}

fn item_currency_kind(cls: u8[:]) -> bool {
    return any(["Currency", "Omen", "IncubatorStackable", "BrequelFruit", "DivinationCard", "MapFragment",
        "AtlasCurrency", "Expedition2Logbooks", "PinnacleKeyStackable", "Breachstone", "InstanceLocalItem",
        "StackableCurrency", "SoulCore"]) { item => item == cls };
}

fn load_item_components(e: ItemComponents&, links: game::Links&, root: u8[:], build: u8[:], lang: u8[:]) {
    if e.tables.len > 0 { return; }
    let names = ["CurrencyItems", "QuestItems", "ItemSpirit", "ClientStrings", "KeywordPopups"];
    wiki_tables(root, build, lang, 2, names, 0, e.bytes, e.columns, e.tables);
    for n in 3 {
        let table = e.tables[n];
        let key = table.column("BaseItemType");
        for row in table.count {
            let item = linked(table, row, key);
            if item < 0 { continue; }
            if n == 0 { e.currency.insert(item, row); }
            else if n == 1 { e.quest.insert(item, row); }
            else { e.spirit.insert(item, row); }
        }
    }
    links.init_links(false); links.keyword_terms(e.tables[4]);
}

fn item_component_text(links: game::Links&, raw: u8[:], currency: bool) -> u8[>..] {
    if !currency { return links.keywords(raw, false); }
    let tags = game::flavour_text(raw);
    var text = str(""); format_replaced(text, tags, "{0}", "#");
    return links.keywords(text, false);
}

root struct ItemWaystones {
    bytes: u8[>..]              = [], columns: game::Column[>..] = [], tables: game::Table[>..] = [],
    rows:  dictionary<i64, i64> = dictionary<i64, i64> {}, levels: dictionary<i64, i64> = dictionary<i64, i64> {},
}
fn item_waystone_fields<Put>(m: ItemWaystones&, root: u8[:], build: u8[:], lang: u8[:], item: i64) -> const u8[:] {
    if m.tables.len == 0 {
        wiki_tables(root, build, lang, 2, ["Maps", "MapTiers"], 0, m.bytes, m.columns, m.tables);
        let maps = m.tables[0]; let tiers = m.tables[1];
        for i in maps.count {
            let base = reference(maps, i, "BaseItemType");
            if base >= 0 { m.rows.insert(base, i); }
        }
        for i in tiers.count {
            let tier = reference(tiers, i, "Tier"); let area = reference(tiers, i, "Level");
            if m.levels.contains(tier) { m.levels.update(tier, -1) { it = -1; }; }
            else { m.levels.insert(tier, area); }
        }
    }
    let row = m.rows.get(item);
    guard row else { return "No matching Maps.dat64 record"; }
    let tier = reference(m.tables[0], row, "Tier"); Put("map_tier", str(tier));
    let level = m.levels.get(tier);
    if !level || level < 0 { return "Missing or ambiguous map area level"; }
    Put("map_area_level", str(level as i64));
    return "";
}

root struct ItemGrants {
    bytes:      u8[>..]              = [], columns: game::Column[>..] = [], tables: game::Table[>..] = [],
    base:       game::RowLinks       = game::RowLinks {}, mods: game::RowLinks = game::RowLinks {},
    max_levels: dictionary<i64, i64> = dictionary<i64, i64> {},
}

fn load_item_grants(g: ItemGrants&, root: u8[:], build: u8[:], lang: u8[:], count: i64) {
    if g.tables.len > 0 { return; }
    let names = ["ItemInherentSkills", "CharacterSkillDisplayMods", "SkillGems", "GemEffects", "GrantedEffects", "GrantedEffectsPerLevel"];
    wiki_tables(root, build, lang, 2, names, 0, g.bytes, g.columns, g.tables);
    let bases = g.tables[0]; let display = g.tables[1]; let levels = g.tables[5];
    g.base.init(count, bases.count);
    for row in bases.count { g.base.add(reference(bases, row, "BaseItemType"), row); }
    var max_mod = -1;
    for row in display.count { max_mod = max(max_mod, reference(display, row, "Mod")); }
    g.mods.init(max_mod + 1, display.count);
    for row in display.count { g.mods.add(reference(display, row, "Mod"), row); }
    for row in levels.count {
        let effect = reference(levels, row, "GrantedEffect"); let level = reference(levels, row, "Level");
        if effect >= 0 { g.max_levels.update(effect, level) { it = max(it, level); }; }
    }
}

fn item_grant_fields<Put>(g: ItemGrants&, base: game::Table&, item: i64, kind: u8[:]) {
    let bases = g.tables[0]; let display = g.tables[1]; let gems = g.tables[2]; let effects = g.tables[3]; let granted = g.tables[4];
    var names: u8[>..] = []; var ids: const u8[:][>..] = []; var effect_rows: i64[>..] = [];
    fn remember(id: u8[:], effect: i64) {
        if id.len == 0 { return; }
        for saved in ids { if saved == id { return; } }
        ids.push(retain(names, id)); effect_rows.push(effect);
    }
    fn skill(row: i64) {
        if row < 0 || row >= gems.count { return; }
        let variants, valid = gems.list(row, gems.column("GemEffects"));
        if !valid { fail("Invalid inherent skill gem effect list."); }
        if variants.count == 0 || variants.missing(0) { return; }
        let variant = variants.integer(0);
        if variant < 0 || variant >= effects.count { return; }
        let effect = reference(effects, variant, "GrantedEffect");
        if effect >= 0 && effect < granted.count { remember(text_at(granted, effect, "Id"), effect); }
    }
    g.base.rows(item) { row =>
        let skills, valid = bases.list(row, bases.column("SkillsGranted"));
        if !valid { fail("Invalid inherent item skill list."); }
        for i in skills.count { if !skills.missing(i) { skill(skills.integer(i)); } }
    };
    if display.count > 0 {
        let mods, valid = base.list(item, base.column("Implicit_Mods"));
        if !valid { fail("Invalid inherent item modifier list."); }
        for i in mods.count {
            if !mods.missing(i) {
                g.mods.rows(mods.integer(i)) { row =>
                    if reference(display, row, "Flag0") == 0 { skill(reference(display, row, "SkillGem")); }
                };
            }
        }
    } else if kind == "Spear" { remember("SpearThrowPlayer", -1); }
    let scaled = any(["Sceptre", "Staff", "Wand", "Bow", "Crossbow", "Warstaff", "Talisman", "FishingRod", "Claw", "Dagger", "Flail", "One Hand Sword", "Two Hand Sword", "One Hand Axe", "Two Hand Axe", "One Hand Mace", "Two Hand Mace"]) { k => k == kind };
    for id, n in ids {
        let prefix = str("inherent_skill", n + 1, "_");
        Put(str(prefix, "id"), id);
        if id == "ShieldBlockPlayer" || id == "ParryPlayer" || id == "SpearThrowPlayer" {
            Put(str(prefix, "min_level"), "0");
            Put(str(prefix, "max_level"), "0");
        } else if scaled {
            let maximum = g.max_levels.get(effect_rows[n]);
            if maximum && maximum > 1 { Put(str(prefix, "max_level"), str(if maximum > 20 { 20 } else { maximum as i64 })); }
        }
    }
}
