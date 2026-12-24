import std;
import dictionary;
import item_stat_text;

// Stored fields and review reasons are keyed by BaseItemTypes row, not localized
// names. Only the derived strings survive after all DAT/CSD inputs are released.
struct SoulCoreFields {
    level:    i64, type_id: const u8[:], type_name: const u8[:], limit: const u8[:],
    ordinary: const u8[:], bonded: const u8[:], help: const u8[:], review: const u8[:], currency_optional: bool,
}
root struct ItemSoulcores {
    ready: bool                            = false, text: u8[>..] = [],
    items: dictionary<i64, SoulCoreFields> = dictionary<i64, SoulCoreFields> {},
}

fn soulcore_lines(ctx: StatContext&, file: i64, stats: game::Table&, effects: game::Table&, row: i64, field: u8[:], issues: u8[>..]&) -> u8[>..] {
    let ids = list_at(effects, row, field); let amounts = list_at(effects, row, str(field, "Values"));
    if ids.count != amounts.count {
        add_issue(issues, str("Augment ", field, " IDs and values have different lengths: ", ids.count, ", ", amounts.count));
        return str("");
    }
    var buf = str(""); var values: game::Stat[>..] = [];
    for i in ids.count {
        let n = ids.integer(i);
        if ids.missing(i) || n < 0 || n >= stats.count {
            add_issue(issues, str("Augment ", field, " missing or duplicate stat ID at slot ", i, ": None"));
            return str("");
        }
        let id = text_at(stats, n, "Id");
        if id.len == 0 || (any(values) { it.id == id }) {
            add_issue(issues, str("Augment ", field, " missing or duplicate stat ID at slot ", i, ": '", id, "'")); return str("");
        }
        let amount = amounts.integer(i);
        values.push(game::Stat { retain(buf, id), amount, amount });
    }
    if values.len == 0 { return str(""); }
    if values.len == 2 && values[0].low == 1 && values[1].low == 1
        && ((values[0].id == "local_maximum_suffixes_allowed_+" && values[1].id == "local_maximum_mods_allowed_+")
          || (values[0].id == "local_non_fox_idols_gain_additional_socketable_mods" && values[1].id == "display_additional_socketable_mods_for_idols"))
        && merged_describes(ctx.book, file, values[0].id, false) && !merged_describes(ctx.book, file, values[1].id, false) {
        let private: const u8[:][] = [];
        let first = ctx.stats_text(file, values[..1], false, issues, private);
        if first.len > 0 { return first; }
    }
    if ctx.lookups.lang == "English" && values.len == 1 && values[0].id == "companions_gain_onslaught_when_you_parry"
        && values[0].low == 1 && !stat_public(stats, ids.integer(0))
        && !merged_describes(ctx.book, file, values[0].id, false) && !ctx.book.suppresses(file, values[0].id) {
        return ctx.links.keywords("[Companion|Companions] gain [Onslaught] when you [Parry] (Hidden)", false);
    }
    return item_stat_text(ctx, file, values, issues);
}

fn load_item_soulcores(s: ItemSoulcores&, root: u8[:], build: u8[:], lang: u8[:], base: game::Table&) {
    if s.ready { return; }
    let names = ["SoulCores", "SoulCoreStats", "SoulCoreStatCategories", "SoulCoreTypes", "SoulCoreLimits",
                 "ItemClasses", "Stats", "ClientStrings", "KeywordPopups", "ClientStrings2"];
    var data = str(""); var cols: game::Column[>..] = []; var tables: game::Table[>..] = [];
    wiki_tables(root, build, lang, 2, names, names.len, data, cols, tables);
    let cores = tables[0]; let effects = tables[1]; let cats = tables[2]; let types = tables[3]; let limits = tables[4]; let classes = tables[5];
    let stats = tables[6]; let strings = tables[7]; let directions = tables[9];
    let base_count = base.count;
    var olroth: i64 = -1;
    for i in base_count {
        if text_at(base, i, "Id") == "Metadata/Items/SoulCores/RuneOlrothsLegacyKingsguard" { olroth = i; break; }
    }
    var rows = game::RowLinks {}; rows.build(cores.count, effects, "SoulCore");
    with_item_stats(root, build, lang, stats, strings, tables[8]) { ctx, file =>
        for i in cores.count {
            let item = reference(cores, i, "BaseItemType");
            if item < 0 || item >= base_count { continue; }
            let typ = reference(cores, i, "Type"); let lim = reference(cores, i, "Limit");
            let dir = reference(cores, i, "Description");
            var help = str(""); var limit = str(""); var type_id = str(""); var name = str("");
            if typ >= 0 {
                type_id = text_at(types, typ, "Id");
                name = ctx.links.keywords(text_at(types, typ, "Name"), false, true);
            }
            var optional = item == olroth;
            if lim >= 0 {
                let ancient = text_at(limits, lim, "Id") == "AncientAugment";
                optional = optional || ancient;
                let pattern = text_at(limits, lim, "Text"); let n = str(integer_at(limits, lim, "Limit"));
                if pattern.len == 0 { limit = str(n); }
                else {
                    var value = str(""); format_replaced(value, pattern, "{0}", n);
                    var both = str(""); format_replaced(both, value, "{}", n);
                    limit = ctx.links.keywords(both, false);
                }
                if dir >= 0 && ancient { help = ctx.links.keywords(text_at(directions, dir, "Text"), false); }
            }
            var ordinary = str(""); var bonded = str(""); var issues = str("");
            rows.rows(i) { j =>
                let cat = reference(effects, j, "StatCategory");
                if cat < 0 || cat >= cats.count { fail("Missing SoulCoreStats.StatCategory."); }
                var target = text_at(cats, cat, "Display");
                if target.len == 0 {
                    let allowed = list_at(cats, cat, "TargetItemClasses");
                    if allowed.count > 0 && !allowed.missing(0) { target = text_at(classes, allowed.integer(0), "Name"); }
                }
                let raw = soulcore_lines(ctx, file, stats, effects, j, "Stats", issues);
                let extra = soulcore_lines(ctx, file, stats, effects, j, "BondedStats", issues);
                let label = ctx.links.keywords(target, false);
                if raw.len > 0 { append_stat(ordinary, str(label, ": ", raw)); }
                if extra.len > 0 { append_stat(bonded, str(label, ": ", extra)); }
            };
            let entry = SoulCoreFields { reference(cores, i, "RequiredLevel"), retain(s.text, type_id), retain(s.text, name),
                retain(s.text, limit), retain(s.text, ordinary), retain(s.text, bonded), retain(s.text, help), retain(s.text, issues), optional };
            s.items.insert(item, entry);
        }
    };
    s.ready = true;
}

fn item_soulcore_fields<Put>(s: ItemSoulcores&, root: u8[:], build: u8[:], lang: u8[:], base: game::Table&, item: i64) -> u8[>..] {
    load_item_soulcores(s, root, build, lang, base);
    let entry = s.items.get(item);
    guard entry else { return str("Missing SoulCore data for ", text_at(base, item, "Id")); }
    if entry.level > 0 { Put("required_level", str(entry.level)); }
    fn put(k: u8[:], v: u8[:]) { if v.len > 0 { Put(k, v); } }
    put("augment_limit", entry.limit); put("augment_type_id", entry.type_id); put("augment_type", entry.type_name);
    put("augment_stat_text", entry.ordinary); put("augment_stat_text_bonded", entry.bonded); put("help_text", entry.help);
    return str(entry.review);
}
