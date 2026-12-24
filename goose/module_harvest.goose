import std;
import dictionary;

root struct HarvestLinks {
    base:       dictionary<const u8[:], i64>  = dictionary<const u8[:], i64> {},
    categories: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    words:      dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    keys:       u8[>..]                       = [],
}

fn init_item_text_links(links: HarvestLinks&, base: game::Table&, words: game::Table&, categories: game::Table&) {
    for i in base.count { let name = text_at(base, i, "Name"); let key = retain(links.keys, name); links.base.update(key, 0) { it++; }; }
    for i in words.count {
        let name = text_at(words, i, "Text");
        if !links.words.contains(name) { links.words.insert(retain(links.keys, name), integer_at(words, i, "Wordlist") == 6); }
    }
    for i in categories.count { let key = retain(links.keys, text_at(categories, i, "Text")); links.categories.insert(key, true); }
}

fn harvest_link(links: HarvestLinks&, name: u8[:], unique: bool = false) -> u8[>..] {
    let count = links.base.get(name);
    if unique {
        let eligible = links.words.get(name);
        if eligible && eligible == true {
            if count || name == "Grand Spectrum" || name == "Precursor's Emblem" { return str("[[", name, "]]"); }
            return str("{{iil|", name, "}}");
        }
    }
    if name == "4x Scarab" { return str("4x [[Scarab]]"); }
    if name == "Torrent's Reclamation" { return str("{{iil|The Torrent's Reclamation|Torrent's Reclamation}}"); }
    if name == "Horned Scarab" || name == "League-Specific Item" || name == "Replica Item" { return str("[[", name, "]]"); }
    for key in ["Cartography Scarab", "Divination Scarab", "Bestiary Scarab", "Sulphite Scarab"] {
        if key == name { return str("[[", name, " (disambiguation)|", name, "]]"); }
    }
    if links.categories.contains(name) || (count && count > 1) { return str("[[", name, "]]"); }
    if count { return str("{{iil|", name, "}}"); }
    return str(name);
}

fn harvest_tags(text: u8[:], links: HarvestLinks&, craft: bool = true) -> u8[>..] {
    var nodes: game::Tag[>..] = []; let error = game::description(text, nodes);
    if error.len > 0 { fail(error); }
    fn wrap(tag: u8[:], body: u8[:]) -> u8[>..] {
        if tag.len == 0 || tag == "size" || tag == "smaller" { return str(body); }
        for plain in ["white", "rare", "enchanted", "craftingfire", "craftingcold", "craftinglightning", "craftingphysical", "craftinglife", "craftingdefences", "craftingchaos", "craftingattack", "craftingcaster", "craftingspeed", "craftingcrit"] {
            if craft && tag == plain { return str("{{c|", tag, "|", body, "}}"); }
        }
        let tags = ["enchanted", "normal", "default", "augmented", "divination", "whiteitem", "magicitem", "rareitem", "gemitem", "uniqueitem", "currencyitem", "corrupted", "fractured", "brequelmutated", "legiondivergent"];
        let colours = ["enchanted", "normal", "default", "augmented", "divination", "white", "magic", "rare", "gem", "unique", "currency", "corrupted", "fractured", "foulborn", "vestigial"];
        for key, n in tags {
            if key != tag { continue; }
            let colour = colours[n];
            if colour == "currency" {
                let left, right, found = split_once(body, "x ");
                if found { return str("{{c|", colour, "|", left, "x ", harvest_link(links, right), "}}"); }
            }
            return str("{{c|", colour, "|", harvest_link(links, body, colour == "unique"), "}}");
        }
        fail(str("Unknown Harvest description tag: ", tag)); return str("");
    }
    // The parser numbers parents before children. Build each child's output
    // before its parent without recursion or a borrowed mutable text buffer.
    var pool: u8[>..] = []; var start: i64[>..] = []; var size: i64[>..] = [];
    start.resize(nodes.len, 0); size.resize(nodes.len, 0);
    for j in nodes.len {
        let i = nodes.len - j - 1; let node = nodes[i]; var body = str(node.text); var child = node.first;
        while child >= 0 { body.append(pool[start[child]..start[child] + size[child]]); child = nodes[child].next; }
        let value = wrap(node.id, body); start[i] = pool.len; size[i] = value.len; pool.append(value);
    }
    return str(pool[start[0]..]);
}

fn harvest_module(t: game::Table[:], out: Drafts&) {
    var links = HarvestLinks {};
    init_item_text_links(links, t[1], t[2], t[3]);
    let table = t[0]; var options = rows(true);
    for i in table.count {
        begin_row(options); string_field(options, "id", text_at(table, i, "Id"));
        string_field(options, "effect_html", harvest_tags(text_at(table, i, "Text"), links));
        let tier = reference(table, i, "Tier"); if tier < 0 { fail(str("Missing Harvest craft tier at row ", i)); }
        raw_field(options, "tier", str(tier)); string_field(options, "effect", text_at(table, i, "Description"));
        raw_field(options, "is_enchant", if integer_at(table, i, "IsEnchant") != 0 { "true" } else { "false" });
        raw_field(options, "is_proportional_to_stack_size", if integer_at(table, i, "IsProportionalToStackSize") != 0 { "true" } else { "false" });
        module_integer(options, "game_mode", table, i, "GameMode"); raw_field(options, "ordinal", str(i));
        let kinds = list_at(table, i, "LifeforceTypes"); let values = list_at(table, i, "LifeforceCosts");
        if kinds.count != values.count { fail(str("Mismatched Harvest lifeforce values at row ", i)); }
        for j in kinds.count {
            let name = game::enum_label("LifeforceTypes", kinds.integer(j)); if name.len == 0 { fail(str("Unknown lifeforce type: ", kinds.integer(j))); }
            raw_field(options, str("cost_", name), str(values.integer(j)));
        }
        end_row(options);
    }
    finish_rows(options, out, "Harvest", "harvest_crafting_options");
}
