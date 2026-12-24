import std;
import dictionary;
import item_stat_text;

struct CharmDescription { text: const u8[:], issues: const u8[:] }
root struct ItemCharms {
    ready: bool                              = false, bytes: u8[>..] = [],
    rows:  dictionary<i64, CharmDescription> = dictionary<i64, CharmDescription> {},
}
fn load_item_charms(c: ItemCharms&, root: u8[:], build: u8[:], lang: u8[:], flasks: game::Table&) {
    if c.ready { return; }
    let names = ["UtilityFlaskBuffs", "BuffDefinitions", "Stats", "ClientStrings", "KeywordPopups"];
    var data = str(""); var columns: game::Column[>..] = []; var tables: game::Table[>..] = [];
    wiki_tables(root, build, lang, 2, names, names.len, data, columns, tables);
    let buffs = tables[0]; let defs = tables[1]; let stats = tables[2];
    with_item_stats(root, build, lang, stats, tables[3], tables[4]) { ctx, file =>
        for row in flasks.count {
            let entries = list_at(flasks, row, "UtilityBuff");
            if entries.count == 0 { continue; }
            var body = str(""); var issues = str("");
            for j in entries.count {
                let b = entries.integer(j);
                if entries.missing(j) || b < 0 || b >= buffs.count { add_issue(issues, "Unresolved charm utility buff"); continue; }
                let rule = reference(buffs, b, "BuffDefinition");
                if rule < 0 || rule >= defs.count { add_issue(issues, "Missing charm buff definition"); continue; }
                let ids = list_at(defs, rule, "Stats"); let amounts = list_at(buffs, b, "StatValues");
                let flags = list_at(defs, rule, "GrantedFlags");
                if ids.count != amounts.count { add_issue(issues, "Charm buff stat IDs and values have different lengths"); continue; }
                var stored = str(""); var values: game::Stat[>..] = [];
                for n in ids.count + flags.count {
                    let is_flag = n >= ids.count; let k = if is_flag { n - ids.count } else { n };
                    let cells = if is_flag { flags } else { ids }; let stat = cells.integer(k);
                    if cells.missing(k) || stat < 0 || stat >= stats.count { add_issue(issues, "Missing charm buff stat ID"); break; }
                    let id = text_at(stats, stat, "Id");
                    if id.len == 0 || (any(values) { it.id == id }) { add_issue(issues, "Missing or duplicate charm buff stat ID"); break; }
                    let value = if is_flag { 1 } else { amounts.integer(k) };
                    values.push(game::Stat { retain(stored, id), value, value });
                }
                if values.len == ids.count + flags.count {
                    let private: const u8[:][] = [];
                    let line = ctx.stats_text(file, values, false, issues, private);
                    if line.len > 0 { append_stat(body, line); }
                }
            }
            c.rows.insert(row, CharmDescription { retain(c.bytes, body), retain(c.bytes, issues) });
        }
    };
    c.ready = true;
}
