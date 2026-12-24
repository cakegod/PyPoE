import std;
import dictionary;
import module_harvest;

// First-game currency, card and quest relations have distinct schema keys and
// markup. Index by BaseItemTypes row; do not identify items by localized name.
root struct ItemCurrency1 {
    links_ready: bool                 = false,
    bytes:       u8[>..]              = [], columns: game::Column[>..] = [], tables: game::Table[>..] = [],
    currency:    dictionary<i64, i64> = dictionary<i64, i64> {}, quest: dictionary<i64, i64> = dictionary<i64, i64> {},
    card:        dictionary<i64, i64> = dictionary<i64, i64> {}, fragment: dictionary<i64, i64> = dictionary<i64, i64> {},
    oil:         dictionary<i64, i64> = dictionary<i64, i64> {},
}

fn item1_currency_kind(kind: u8[:]) -> bool {
    return any(["Currency", "DelveStackableSocketableCurrency", "IncubatorStackable", "Breachstone",
        "InstanceLocalItem", "Gold", "BrequelFruit", "StackableCurrency", "DivinationCard", "HarvestSeed",
        "HarvestPlantBooster", "MapFragment"]) { v => v == kind };
}

fn init_item_currency1(e: ItemCurrency1&, links: HarvestLinks&, root: u8[:], build: u8[:], lang: u8[:], base: game::Table&) {
    if e.tables.len > 0 { return; }
    let names = ["CurrencyItems", "QuestItems", "DivinationCardArt", "MapFragmentMods", "BlightCraftingItems", "ClientStrings", "Words", "ItemClassCategories", "Mods"];
    wiki_tables(root, build, lang, 1, names, names.len, e.bytes, e.columns, e.tables);
    for field, n in ["BaseItemTypesKey", "Item", "BaseItemTypesKey", "BaseItemTypesKey", "Oil"] {
        let table = e.tables[n]; let col = table.column(field);
        for row in table.count {
            let item = linked(table, row, col);
            if item < 0 { continue; }
            if n == 0 { e.currency.insert(item, row); }
            else if n == 1 { e.quest.insert(item, row); }
            else if n == 2 { e.card.insert(item, row); }
            else if n == 3 { e.fragment.insert(item, row); }
            else { e.oil.insert(item, row); }
        }
    }
    init_item_text_links(links, base, e.tables[6], e.tables[7]);
}

fn item1_lines(raw: u8[:]) -> u8[>..] {
    var result = str("");
    for c in raw { if c == '\n' { result.append("<br>"); } else if c != '\r' { result.push(c); } }
    return result;
}

fn item1_currency_fields<Put>(e: ItemCurrency1&, rich: HarvestLinks&, links: game::Links&, kind: u8[:], item: i64) -> const u8[:] {
    if kind == "QuestItem" {
        let row = e.quest.get(item); guard row else { return ""; }
        let strings = e.tables[5];
        for field, i in ["HelpText", "Description"] {
            let idx = reference(e.tables[1], row, field);
            if idx >= 0 { let raw = text_at(strings, idx, "Text"); if raw.len > 0 { Put(if i == 0 { "help_text" } else { "description" }, if i == 0 { item1_lines(raw) } else { str(raw) }); } }
        }
        return "";
    }
    if !item1_currency_kind(kind) { return ""; }
    let row = e.currency.get(item); guard row else { return "No matching CurrencyItems.dat64 record"; }
    let table = e.tables[0]; Put("stack_size", str(integer_at(table, row, "StackSize")));
    let d = text_at(table, row, "Description");
    if d.len > 0 {
        let text = links.keywords(item1_lines(harvest_tags(d, rich, false)), true);
        if kind == "IncubatorStackable" { var s = str(""); format_replaced(s, text, "{0}", "#"); Put("description", s); }
        else { Put("description", text); }
    }
    let h = text_at(table, row, "Directions"); if h.len > 0 { Put("help_text", links.keywords(item1_lines(h), true)); }
    let tab = integer_at(table, row, "CurrencyTab_StackSize"); if tab > 0 { Put("stack_size_currency_tab", str(tab)); }
    if kind == "DivinationCard" {
        let card = e.card.get(item); guard card else { return "No matching DivinationCardArt.dat64 record"; }
        let effects = list_at(e.tables[2], card, "Effects"); var joined = str("");
        for n in effects.count { if n > 0 { joined.push('-'); } joined.append(game::enum_label("CardAnimatedEffects", effects.integer(n))); }
        if joined.len > 0 { Put("card_effects", joined); }
    }
    if kind == "StackableCurrency" {
        let oil = e.oil.get(item); if oil { Put("blight_item_tier", str(integer_at(e.tables[4], oil, "Tier"))); }
    }
    if kind == "MapFragment" {
        let fragment = e.fragment.get(item); if fragment {
            Put("map_fragment_limit", str(integer_at(e.tables[3], fragment, "MapFragmentLimit")));
            let mods = list_at(e.tables[3], fragment, "ModsKeys");
            for n in mods.count { if !mods.missing(n) { Put(str("map_fragment_bonus", n + 1), text_at(e.tables[8], mods.integer(n), "Id")); } }
        }
    }
    return "";
}
