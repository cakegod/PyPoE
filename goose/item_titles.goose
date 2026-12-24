import std;
import dictionary;

// Editorial exceptions are keyed by stable client ID, not English display names.
struct ItemArticleRule { suffix: const u8[:] = "-", display: const u8[:] = "-", page: const u8[:] = "-", icon: const u8[:] = "-" }
struct ItemSiblings { count: i64, a: i64, b: i64 }
root struct ItemTitles {
    bytes:      u8[>..]                                  = [], drafted: bool = false,
    duplicates: dictionary<const u8[:], ItemSiblings>    = dictionary<const u8[:], ItemSiblings> {},
    rules:      dictionary<const u8[:], ItemArticleRule> = dictionary<const u8[:], ItemArticleRule> {},
    drafts:     dictionary<i64, const u8[:]>             = dictionary<i64, const u8[:]> {},
}
fn article_rules(t: ItemTitles&, first: bool = false) {
    let rules = if first { embed_file("data/item-article-rules1.tsv")[..] } else { embed_file("data/item-article-rules.tsv")[..] };
    for line in split(rules, '\n') {
        if line.len == 0 || line[0] == '#' { continue; }
        let fields = split(line, '\t');
        if fields.len != 5 { fail("Invalid item article rule."); }
        t.rules.insert(fields[0], ItemArticleRule { fields[1], fields[2], fields[3], fields[4] });
    }
}
fn sibling(t: ItemTitles&, name: u8[:], row: i64) {
    let found = t.duplicates.get(name);
    if found { found.count++; found.b = row; }
    else { t.duplicates.insert(retain(t.bytes, name), ItemSiblings { 1, row, -1 }); }
}
fn article_identity(t: ItemTitles&, id: u8[:], name: u8[:], english: bool, display: u8[>..]&, page: u8[>..]&, icon: u8[>..]&, first: bool = false) -> bool {
    display.append(name);
    let known = t.rules.get(id);
    if !known { page.append(name); return false; }
    if english && known.display != "-" { display.clear(); display.append(known.display); }
    page.append(if english && known.page != "-" { known.page } else { display[..] });
    if english && known.page != "-" { icon.append(known.page); }
    let fixed = english && known.suffix != "-";
    if fixed {
        if known.suffix != "=" { page.append(known.suffix); }
        if first || known.suffix != "=" { icon.clear(); icon.append(page); }
    }
    if known.icon != "-" { icon.clear(); icon.append(known.icon); }
    return fixed;
}
fn item_quest_pair(extra: ItemComponents&, base: game::Table&, classes: game::Table&, a: i64, b: i64) -> bool {
    let ka = field_text(classes, reference(base, a, "ItemClass"), classes.column("Id"));
    let kb = field_text(classes, reference(base, b, "ItemClass"), classes.column("Id"));
    if (ka == "QuestItem") == (kb == "QuestItem") { return false; }
    let quest = if ka == "QuestItem" { a } else { b };
    let other = if ka == "QuestItem" { kb[..] } else { ka[..] };
    if other != "StackableCurrency" && other != "MapFragment" && other != "Breachstone" && other != "PinnacleKeyStackable" { return false; }
    let va = reference(base, a, "ItemVisualIdentity");
    if va < 0 || va != reference(base, b, "ItemVisualIdentity") { return false; }
    let q = extra.quest.get(quest);
    return q && reference(extra.tables[1], q, "TriggeredQuestFlag") >= 0;
}
fn item_local_drafts(t: ItemTitles&, root: u8[:], patch: u8[:], lang: u8[:], base: game::Table&, classes: game::Table&) {
    if t.drafted { return; } t.drafted = true;
    var paths: u8[][>..] = [];
    for table in ["QuestItems", "Tags"] {
        if lang.len > 0 && lang != "English" { paths.push(item_path(2, lang, table)); }
        paths.push(item_path(2, "English", table));
    }
    var index = storage::Index {};
    if !storage::index_data(root, paths[..], index) { fail("Cannot read item discovery index."); }
    let src = Source { root, patch, lang, index }; var choices: Choice[>..] = [];
    catalogue(src, base, classes, false, t.bytes, choices, true);
    for pick in choices { t.drafts.insert(pick.target, pick.name); }
}
