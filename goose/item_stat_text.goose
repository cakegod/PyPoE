import std;

// Load stat translations and keyword identity once per item component family.
// Joins supply game tables; the item does not pretend to be a weapon or gem.
fn with_item_stats<Run>(root: u8[:], build: u8[:], lang: u8[:], stats: game::Table&, strings: game::Table&, keywords: game::Table&) {
    let path = csd_path(false, "stat_descriptions.csd");
    var index = storage::Index {};
    var lookups = Quantifiers { root, build, lang, 2, index };
    lookups.tables.insert("Stats", stats); lookups.tables.insert("ClientStrings", strings);
    var paths: const u8[:][>..] = []; paths.push(path[..]);
    lookups.register(paths);
    if !storage::index_data(root, paths, index) { fail("Cannot index item stat descriptions."); }
    var book = game::Descriptions {};
    let file = load_csd(book, root, path, lang, index);
    var links = game::Links {}; links.init_links(false);
    if lang == "English" { links.keyword_terms(keywords); }
    else {
        var bytes: u8[>..] = []; var cols: game::Column[>..] = []; var tables: game::Table[>..] = [];
        wiki_tables(root, build, "English", 2, ["KeywordPopups"], 1, bytes, cols, tables);
        links.keyword_terms(tables[0]);
    }
    var clients = game::RowIndex {};
    let ctx = StatContext { false, book, links, strings, clients, lookups };
    Run(ctx, file);
}

fn item_stat_conditions(stats: game::Stat[>..]&) {
    fn flag(id: const u8[:], condition: const u8[:]) {
        var present = false; var set = false;
        for stat in stats { if stat.id == id { present = true; } if stat.id == condition { set = true; } }
        if present && !set { stats.push(game::Stat { condition, 0, 0 }); }
    }
    flag("local_physical_damage_+%", "local_weapon_no_physical_damage");
    flag("base_number_of_crossbow_bolts", "quality_display_base_number_of_crossbow_bolts_is_gem");
}

fn item_stat_text(ctx: StatContext&, file: i64, stats: game::Stat[>..]&, issues: u8[>..]&) -> u8[>..] {
    item_stat_conditions(stats);
    let private: const u8[:][] = [];
    return ctx.stats_text(file, stats, false, issues, private);
}
