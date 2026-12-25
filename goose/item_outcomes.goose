import std;
import dictionary;
import item_stat_text;

// Component row numbers are patch-local; base-item IDs and client strings are never hard-coded.
struct OutcomeText { body: const u8[:], issue: const u8[:] }
root struct ItemOutcomes {
    bytes: u8[>..] = [], columns: game::Column[>..] = [], tables: game::Table[>..] = [],
    // Each of the first six source tables is keyed by BaseItemType. Keep duplicates visible.
    rows:     i32[>..]         = [], counts: i32[>..] = [],
    rendered: bool             = false, descriptions: u8[>..] = [],
    essence:  OutcomeText[>..] = [], ordinary: OutcomeText[>..] = [], fractured: OutcomeText[>..] = [],
}

fn load_item_outcomes(s: ItemOutcomes&, root: u8[:], build: u8[:], lang: u8[:], count: i64) {
    if s.tables.len > 0 { return; }
    let names = ["TieredCurrency", "Essences", "BlightCraftingItems", "AbyssBenchTicketTypes", "ConquerorsCurrencyTypes", "LiquidEmotionOutcomes",
                 "EssenceMods", "EssenceTargetItemCategories", "Mods", "ModType", "Stats", "ClientStrings", "KeywordPopups"];
    wiki_tables(root, build, lang, 2, names, 0, s.bytes, s.columns, s.tables);
    for pos in count * 6 { s.rows.push(-1); s.counts.push(0); }
    for n in 6 { let t = s.tables[n];
        for row in t.count { let owner = reference(t, row, "BaseItemType");
            if owner >= 0 && owner < count { let at = owner * 6 + n; s.rows[at] = row as i32; s.counts[at]++; }
        }
    }
}

// Liquid outcomes distinguish a missing pair from an empty slot; e.g. three
// equal primary jewels without a Diamond are not an “all jewels” outcome.
fn outcome_pair_groups(pairs: i64[:]) -> i64 {
    if pairs.len != 8 { return 0; }
    for i in 2..8 { if pairs[i] != pairs[i % 2] { return 4; } }
    return 1;
}

fn outcome_mod_text(s: ItemOutcomes&, ctx: StatContext&, file: i64, row: i64, liquid: bool, issue: u8[>..]&) -> u8[>..] {
    let mods = s.tables[8]; let types = s.tables[9]; let stats = s.tables[10];
    if row < 0 || row >= mods.count { return str(""); }
    var values:   game::Stat[>..]  = []; var names: u8[>..] = []; var ordered: i64[>..] = [];
    var retained: const u8[:][>..] = [];
    if liquid { retained.push("local_jewel_effect_base_radius"); }
    let mid = text_at(mods, row, "Id");
    for slot in game::stat_slots(mods, false) {
        let n = linked(mods, row, slot.link);
        if n < 0 { continue; }
        if n >= stats.count { add_issue(issue, str(mid, ": invalid linked stat")); return str(""); }
        ordered.push(n);
        let low = mods.cells(row, slot.low); let high = mods.cells(row, slot.high);
        if low.missing(0) || high.missing(0) || (low.integer(0) == 0 && high.integer(0) == 0) { continue; }
        let key = retain(names, text_at(stats, n, "Id"));
        let value = game::Stat { key, low.integer(0), high.integer(0) };
        let actual = if find(mid, "Inverted") >= 0 { inverted(value) } else { value };
        var repeat = false;
        for old in values { if old.id == actual.id {
            if old.low != actual.low || old.high != actual.high { add_issue(issue, str(mid, ": conflicting ranges for ", key)); return str(""); }
            repeat = true; break;
        } }
        if repeat { continue; }
        values.push(actual);
    }
    if !liquid {
        let typ = reference(mods, row, "ModType");
        if typ >= 0 && typ < types.count {
            let refs, ok = types.list(typ, types.column("Stat"));
            var complete = ok && refs.count == ordered.len;
            if complete { for n, i in ordered { if refs.missing(i) || refs.integer(i) != n { complete = false; break; } } }
            if complete { item_stat_conditions(values); }
        }
    }
    // Do not assume a future essence or jewel always uses the default CSD.
    let domains = game::mod_domains(false, ctx.lookups.build);
    let code = reference(mods, row, "Domain");
    var selected = file;
    if code > 0 && code <= domains.len {
        let csd = game::mod_csd(false, domains[code - 1], reference(mods, row, "GenerationType"));
        if csd != "stat_descriptions.csd" {
            let path = csd_path(false, csd); selected = ctx.book.source(path);
            if selected < 0 {
                var idx = storage::Index {};
                if !storage::index_data(ctx.lookups.root, [path[..]], idx) { fail(str("Cannot index item modifier stat descriptions: ", csd)); }
                selected = load_csd(ctx.book, ctx.lookups.root, path, ctx.lookups.lang, idx);
            }
        }
    }
    return ctx.stats_text(selected, values, false, issue, retained, -1, false, liquid);
}

fn outcome_label(ctx: StatContext&, key: u8[:], problem: u8[>..]&) -> u8[>..] {
    if ctx.clients.count() == 0 && !ctx.clients.build(ctx.strings, ctx.strings.column("Id")) {
        add_issue(problem, "invalid ClientStrings index"); return str("");
    }
    let r = ctx.clients.lookup(key);
    let value, ok = area_text_opt(ctx.strings, r, "Text");
    if !ok || value.len == 0 { add_issue(problem, str("empty client string ", key)); }
    return value;
}

fn outcome_liquid(s: ItemOutcomes&, ctx: StatContext&, file: i64, row: i64, fractured: bool, problem: u8[>..]&) -> u8[>..] {
    let t = s.tables[5]; let mods = s.tables[8];
    let jewels = ["Ruby", "Sapphire", "Emerald", "Diamond"];
    let heads = ["LiquidEmotionStr", "LiquidEmotionInt", "LiquidEmotionDex", "LiquidEmotionDiamond"];
    let affixes = ["Prefix", "Suffix"];
    var refs: i64[8] = [-1; 8];
    for j in 4 { for a in 2 { refs[2 * j + a] = reference(t, row, str(jewels[j], affixes[a])); } }
    let groups = outcome_pair_groups(refs[..]); var lines = str("");
    for j in groups {
        var shown = false;
        for a in 2 {
            let n = refs[2 * j + a]; if n < 0 { continue; }
            if n >= mods.count { add_issue(problem, "invalid jewel modifier reference"); return str(""); }
            var mod_issue = str("");
            let words = outcome_mod_text(s, ctx, file, n, true, mod_issue);
            if mod_issue.len > 0 { add_issue(problem, mod_issue); }
            if words.len == 0 { add_issue(problem, str("no text for ", text_at(mods, n, "Id"))); return str(""); }
            let radius = reference(mods, n, "RadiusJewelType");
            var rendered = str("");
            if radius == 1 || radius == 2 {
                let format = outcome_label(ctx, if radius == 1 { "ModStatJewelAddToSmall" } else { "ModStatJewelAddToNotable" }, problem);
                if find(format, "{0}") < 0 { add_issue(problem, "missing radius stat placeholder"); return str(""); }
                format_replaced(rendered, format, "{0}", words);
            } else if radius == 3 { rendered.append(words); }
            else { add_issue(problem, str("unknown jewel radius type ", radius)); return str(""); }
            let head = if shown { "LiquidEmotionAllGemsEitherMod" } else if groups == 1 { "LiquidEmotionAllGems" } else { heads[j] };
            let label = outcome_label(ctx, head, problem);
            let slot = outcome_label(ctx, str("UnifiedCraftingCategory", affixes[a]), problem);
            if label.len == 0 || slot.len == 0 { return str(""); }
            // Radius wrappers can themselves contain game keyword tokens.
            let plain = ctx.links.keywords(rendered, false, true);
            if lines.len > 0 { lines.append("<br>"); }
            format(lines, label, " ", slot, ": ");
            if fractured { format(lines, "{{c|fractured|", plain, "}}"); } else { lines.append(plain); }
            shown = true;
        }
    }
    if lines.len == 0 { add_issue(problem, "no jewel modifiers"); }
    return lines;
}

fn prepare_outcome_text(s: ItemOutcomes&, root: u8[:], build: u8[:], lang: u8[:]) {
    if s.rendered { return; } s.rendered = true;
    let essence = s.tables[1]; let choices = s.tables[6]; let targets = s.tables[7];
    var by_essence = game::RowLinks {}; by_essence.build(essence.count, choices, "Essence");
    with_item_stats(root, build, lang, s.tables[10], s.tables[11], s.tables[12]) { ctx, file =>
        for row in essence.count {
            var lines = str(""); var issue = str("");
            by_essence.rows(row) { choice =>
                let target, have = area_text_opt(targets, reference(choices, choice, "TargetItemCategory"), "Text");
                let name = ctx.links.keywords(target, false);
                let explicit, ok = area_text_opt(choices, choice, "Text");
                var effect = str("");
                if ok && explicit.len > 0 { effect.append(ctx.links.keywords(explicit, false)); }
                else {
                    var n = reference(choices, choice, "Mod");
                    if n < 0 { n = reference(choices, choice, "DisplayMod"); }
                    if n >= 0 { effect.append(outcome_mod_text(s, ctx, file, n, false, issue)); }
                }
                if name.len > 0 || effect.len > 0 {
                    if lines.len > 0 { lines.append("<br>"); } lines.append(name);
                    if name.len > 0 && effect.len > 0 { lines.append(": "); } lines.append(effect);
                }
            };
            s.essence.push(OutcomeText { retain(s.descriptions, lines), retain(s.descriptions, issue) });
        }
        for r in s.tables[5].count {
            for broken in [false, true] {
                var problem = str(""); let text = outcome_liquid(s, ctx, file, r, broken, problem);
                let outcome = OutcomeText { retain(s.descriptions, text), retain(s.descriptions, problem) };
                if broken { s.fractured.push(outcome); } else { s.ordinary.push(outcome); }
            }
        }
    };
}

fn item_outcome_fields<Put>(s: ItemOutcomes&, root: u8[:], build: u8[:], lang: u8[:], base: game::Table&, item: i64, currency: game::Table&, currency_row: i64, description: u8[:], hold: u8[>..]&) {
    load_item_outcomes(s, root, build, lang, base.count);
    fn row(n: i64) -> i64 {
        let pos = item * 6 + n;
        if s.counts[pos] > 1 {
            let names = ["TieredCurrency", "Essences", "BlightCraftingItems", "AbyssBenchTicketTypes", "ConquerorsCurrencyTypes"];
            fail(str("Multiple ", names[n], ".dat64 matches found for ", text_at(base, item, "Id")));
        }
        return if s.counts[pos] == 1 { s.rows[pos] as i64 } else { -1 };
    }
    fn nonzero(n: i64, r: i64, col: u8[:], key: u8[:]) {
        let value, ok = area_int(s.tables[n], r, col);
        if ok && value != 0 { Put(key, str(value)); }
    }
    let action, action_ok = area_text_opt(currency, currency_row, "Action");
    if starts_with(action, "conquerors_reforge_") {
        let r = row(4);
        if r >= 0 { nonzero(4, r, "MinimumModLevel", "crafting_mod_level_min"); nonzero(4, r, "MaximumItemLevel", "crafting_item_level_max"); }
        else { add_issue(hold, "No matching ConquerorsCurrencyTypes.dat64 record"); }
    }
    let basic = row(0); if basic >= 0 { nonzero(0, basic, "MinimumModLevel", "crafting_mod_level_min"); }
    let essence = row(1);
    if essence >= 0 {
        let id, ok = area_ref_id(s.tables[1], essence, "MonsterMod", s.tables[8]);
        if ok && id.len > 0 { Put("essence_monster_modifier_ids", id); }
        prepare_outcome_text(s, root, build, lang);
        let text = s.essence[essence];
        if text.body.len > 0 { var lines = str(description); if lines.len > 0 { lines.append("<br>"); } lines.append(text.body); Put("description", lines); }
        if text.issue.len > 0 { add_issue(hold, text.issue); }
    }
    let liquid = action == "use_liquid_emotion" || action == "use_liquid_emotion_then_fracture";
    if liquid {
        let count = s.counts[item * 6 + 5]; let found = s.rows[item * 6 + 5];
        if count != 1 { add_issue(hold, str("Incomplete liquid emotion outcomes: expected one LiquidEmotionOutcomes row, found ", count)); }
        else {
            prepare_outcome_text(s, root, build, lang);
            let text = if action == "use_liquid_emotion" { s.ordinary[found] } else { s.fractured[found] };
            if text.issue.len > 0 { if text.body.len == 0 { add_issue(hold, str("Incomplete liquid emotion outcomes: ", text.issue)); } else { add_issue(hold, text.issue); } }
            if text.body.len > 0 { var lines = str(description); if lines.len > 0 { lines.append("<br><br>"); } lines.append(text.body); Put("description", lines); }
        }
    }
    let blight = row(2); if blight >= 0 {
        let value, ok = area_int(s.tables[2], blight, "Tier"); if ok { Put("liquid_emotion_tier", str(value)); }
        let id, has = area_ref_id(s.tables[2], blight, "EnchantedMod", s.tables[8]); if has && id.len > 0 { Put("liquid_emotion_mod", id); }
    }
    let abyss = row(3); if abyss >= 0 { nonzero(3, abyss, "MinimumModLevel", "crafting_mod_level_min"); nonzero(3, abyss, "MaximumItemLevel", "crafting_item_level_max"); }
}
