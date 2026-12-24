import std;
import dictionary;

root struct ItemIdentity1 {
    ready: bool                         = false, bytes: u8[>..] = [], quest: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    souls: dictionary<i64, const u8[:]> = dictionary<i64, const u8[:]> {}, tinctures: dictionary<i64, bool> = dictionary<i64, bool> {},
}

fn item1_series_number(id: u8[:], sep: u8[:], count: i64) -> i64 {
    let at = rfind(id, sep); if at < 0 { fail(str("Missing item series ordinal: ", id)); }
    let n, ok = parse_int(id[at + sep.len..]); if !ok || n <= 0 || n > count { fail(str("Invalid item series ordinal: ", id)); } return n;
}

fn item1_identity_support(s: ItemIdentity1&, root: u8[:], build: u8[:], lang: u8[:], base: game::Table&) {
    if s.ready { return; } s.ready = true;
    var data: u8[>..] = []; var columns: game::Column[>..] = []; var tables: game::Table[>..] = [];
    wiki_tables(root, build, lang, 1, ["Quest", "Tinctures", "PantheonSouls", "PantheonPanelLayout"], 4, data, columns, tables);
    let quests = tables[0]; for i in quests.count {
        let name = text_at(quests, i, "Id"); if !s.quest.contains(name) { s.quest.insert(retain(s.bytes, name), retain(s.bytes, text_at(quests, i, "Name"))); }
    }
    for i in tables[1].count { s.tinctures.insert(reference(tables[1], i, "BaseItem"), true); }
    let souls = tables[2]; let panels = tables[3]; var counts: i64[>..] = []; counts.resize(panels.count, 0);
    for i in souls.count { let panel = reference(souls, i, "PanelLayout"); if panel >= 0 && panel < counts.len { counts[panel]++; } }
    for i in souls.count {
        let panel = reference(souls, i, "PanelLayout"); let item = reference(souls, i, "CapturedVessel");
        if panel < 0 || panel >= panels.count || item < 0 || item >= base.count { continue; }
        var title = str("Captured Soul (", gem_id_words(text_at(panels, panel, "Id")), " upgrade");
        if integer_at(panels, panel, "IsMajorGod") != 0 { let n = item1_series_number(text_at(base, item, "Id"), "Upgrade", counts[panel]); format(title, " ", n, " of ", counts[panel]); }
        title.push(')'); s.souls.insert(item, retain(s.bytes, title));
    }
}

// A missing answer is intentionally skipped rather than overwriting an ambiguous article.
fn item1_quest_title(s: ItemIdentity1&, id: u8[:], name: u8[:], page: u8[>..]&, icon: u8[>..]&) -> bool {
    let prefix = "Metadata/Items/QuestItems/"; if !starts_with(id, prefix) { return false; }
    let path = id[prefix.len..]; let parts = split(path, '/'); if parts.len != 2 { return false; }
    let family = parts[0]; let leaf = parts[1];
    fn qualified(label: u8[:]) { page.clear(); format(page, name, " (", label, ")"); }
    if (family == "SkillBooks" || starts_with(family, "Act")) && starts_with(leaf, "Book-") {
        var key = leaf[5..]; if key.len >= 2 && key[key.len - 2] == 'v' && gem_is_digit(key[key.len - 1]) { if key[key.len - 1] != '0' { return false; } key = key[..key.len - 2]; }
        let q = s.quest.get(key); if q { qualified(q); return true; }
    }
    if family == "SkillBooks" && starts_with(leaf, "Descent2_") { qualified(str("Descent ", leaf[9..])); return true; }
    if family == "SkillBooks" && starts_with(leaf, "BanditRespec") { qualified(leaf[12..]); return true; }
    if family == "Act7" && leaf.len == 8 && starts_with(leaf, "Firefly") && leaf[7] >= '1' && leaf[7] <= '7' { qualified(str(leaf[7..], " of 7")); icon.clear(); icon.append(page); return true; }
    return false;
}

fn item1_article(t: ItemTitles&, s: ItemIdentity1&, root: u8[:], build: u8[:], lang: u8[:], base: game::Table&, i: i64, id: u8[:], name: u8[:], kind: u8[:], display: u8[>..]&, page: u8[>..]&, icon: u8[>..]&) -> bool {
    let english = lang.len == 0 || lang == "English";
    let fixed = t.article_identity(id, name, english, display, page, icon, true); if fixed { return true; }
    let group = t.duplicates.get(page);
    if kind == "PantheonSoul" && english { item1_identity_support(s, root, build, lang, base); let soul = s.souls.get(i); if !soul { return false; } page.clear(); page.append(soul); icon.clear(); icon.append(soul); return true; }
    if !group || group.count <= 1 { return true; }
    if kind == "UniqueFragment" && english { let n = item1_series_number(id, "_", group.count); format(page, " (", n, " of ", group.count, ")"); icon.clear(); icon.append(page); return true; }
    for accepted in ["MapFragment", "DivinationCard", "LabyrinthMapItem", "MiscMapItem", "DelveStackableSocketableCurrency", "AtlasRegionUpgradeItem", "IncubatorStackable", "Breachstone"] { if accepted == kind { return true; } }
    if kind == "Tincture" || kind == "QuestItem" { item1_identity_support(s, root, build, lang, base); if kind == "Tincture" { return s.tinctures.contains(i); } return item1_quest_title(s, id, name, page, icon); }
    return false;
}
