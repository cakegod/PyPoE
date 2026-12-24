import knowledge from "../knowledge";
import profiling from "../profiling";
import fixtures_dat from "./fixtures_dat";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn verify<T>(t: T&, first: bool, rules: u8[:], defaults: u8[:], stats: game::Stat[:], expected: u8[:], problem: u8[:] = "", standalone: bool = false) {
    var book = game::Descriptions {};
    let indexed = book.index_text("mods.csd", rules, "English") && book.index_text("stat_descriptions.csd", defaults, "English");
    if !indexed { t.fail(book.error); }
    var links = game::Links {};
    var columns: game::Column[>..] = [];
    let strings = game::Table { "", columns[..], 8, 0, 0, 0 };
    var clients = game::RowIndex {};
    var index = storage::Index {};
    let q = Quantifiers { "", "", "English", if first { 1 } else { 2 }, index };
    let ctx = StatContext { first, book, links, strings, clients, q };
    var issues: u8[>..] = [];
    let private: const u8[:][] = [];
    let text = ctx.stats_text(0, stats, standalone, issues, private, if defaults.len > 0 { 1 } else { -1 });
    t.equal(text, expected);
    t.equal(issues, problem);
}

fn test_stat_render(t: Test&) {
    let x = game::Stat { "x", 1, 1 };
    let y = game::Stat { "y", 2, 2 };
    let z = game::Stat { "z", 3, 3 };
    let original = "description\n1 x\n1\n# \"Original {0}\"\n";
    let different = "description\n1 x\n1\n# \"Different {0}\"\n";
    t.each_case([true, false]) { first =>
        verify(t, first, "description\n1 x\n1\n# \"<enchanted>{{{0}% increased Pack size}}\"\ndescription\n1 y\n1\n# \"<goldname>{{Bonus {0:+d}}}\"\ndescription\n1 z\n1\n# \"<nemesismod>{{No change}}\"", "", [game::Stat { "x", 5, 10 }, game::Stat { "y", 3, 3 }, game::Stat { "z", 1, 1 }], "(5-10)% increased Pack size<br>Bonus +3<br>No change");
        verify(t, first, "description\n1 y\n1\n# \"Extra {0}\"", original, [x, y], "Extra 2<br>Original 1 (Hidden)");
        verify(t, first, str(different, "description\n1 a\n1\n# \"Extra A {0}\"\ndescription\n1 b\n1\n# \"Extra B {0}\""), original, [x, game::Stat { "b", 2, 2 }, game::Stat { "a", 3, 3 }], "<span class=\"tooltip\" title=\"Original 1\">Different 1</span><br>Extra B 2<br>Extra A 3");
        verify(t, first, "no_description x", str(original, "description\n1 y\n1\n# \"Shown {0}\""), [x, y, z], "Shown 2 (Hidden)", "Missing translation for z");
        verify(t, first, original, "", [x, x], "Original 1");
        for domain, i in ["expedition_relic", "watchstone", "harvest_tree", "legion_monolith"] {
            if !first && i != 0 { continue; }
            let wording = if first { ["expedition_relic", "atlas", "harvest", "legion"][i] } else { "expedition_relic_special" };
            t.equal(game::mod_csd(first, domain, 1), str(wording, "_stat_descriptions.csd"));
            verify(t, first, str("description\n1 x\n1\n# \"", wording, " {0}\""), "", [game::Stat { "x", 7, 7 }], str(wording, " 7"));
        }
        verify(t, first, "description\n2 local_power companion\n1\n# # \"{0} Power\"", "", [game::Stat { "local_power", 100, 100 }], "100 Power", "Translation assumed zero for missing inputs: companion");
        verify(t, first, "description\n2 local_power override\n2\n# 0 \"{0} Power\"\n# 1 \"No Power\"\ndescription\n2 local_power unknown_max\n1\n# # \"{0} to {1} Power\"", "", [game::Stat { "local_power", 100, 100 }], "100 Power", "", true);
    };
}

fn test_escaped_reforge_placeholder(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "", "1.0.0.1", "English", 2, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    q.tables.insert("ConquerorsCurrencyTypes", default<game::Table>());
    check_lookup(t, q, "Using {0}", "conquerors_reforge_currency_hash_index 1", [1], "Using &lt;Reforge Currency&gt;");
}

fn test_keystone_identity(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "", "", "English", 1, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    let fields = game::layout("Version:ref|out StatValue:int InternalVersion:int Conqueror:ref|string", 8);
    var data = Fake {};
    data.fake_init(32);
    for name, i in ["Zerphi", "Mazcotl", "Rakiata"] {
        data.fake_row();
        data.fake_ref(i, 0, [1, 1, 2][i]);
        data.fake_int(i, 16, 2);
        data.fake_int(i, 20, [0, 1, 0][i]);
        data.fake_text(i, 24, name);
    }
    data.fake_finish();
    let table = game::open_dat(data.data, fields, 8);
    t.equal(table.count, 3);
    q.tables.insert("AlternateTreeVersionKeystones", table);
    for expected, i in ["2: Zerphi", "2: Mazcotl", "4: Rakiata", "2: &lt;random Historical Figure&gt;"] {
        t.named(expected) {
            let low = [[1, 5, 2, 0], [1, 5, 2, 1], [2, 5, 2, 0], [1, 5, 1, 0]][i];
            var high = low;
            if i == 3 { high[2] = 3; }
            var labels:  game::StatLabel[>..] = [];
            var bytes:   u8[>..]              = [];
            var numeric: u8[>..]              = [];
            t.equal(q.lookup_slots("double 1 alternate_tree_version_keystone 3 1 4", low, high, labels, bytes, numeric), "");
            let text, ok = game::render_stat("{0}: {2}", numeric, low, high, false, 0, false, labels);
            t.truth(ok);
            t.equal(text, expected);
        };
    }
}

fn check_lookup<T>(t: T&, q: Quantifiers&, template: u8[:], modifiers: u8[:], values: i64[:], expected: u8[:], upper: i64[:] = []) {
    var labels:  game::StatLabel[>..] = [];
    var bytes:   u8[>..]              = [];
    var numeric: u8[>..]              = [];
    let high = if upper.len > 0 { upper } else { values };
    t.equal(q.lookup_slots(modifiers, values, high, labels, bytes, numeric), "");
    let text, ok = game::render_stat(template, numeric, values, upper, false, 0, false, labels);
    t.truth(ok);
    t.equal(text, expected);
}

fn test_lazy_item_class(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "tests/fixtures/minimal_data", "", "English", 1, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    t.equal(q.tables.count, 0);
    check_lookup(t, q, "Class: {0}", "mod_value_to_item_class 1", [5], "Class: Rings");
    t.equal(q.tables.count, 1);
    t.truth(q.tables.contains("ItemClasses"));
}

fn test_drop_choices(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "", "1.0.0.1", "English", 2, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    var classes = Fake {};
    classes.fake_init(16);
    classes.fake_row();
    classes.fake_text(0, 0, "LifeFlask");
    classes.fake_text(0, 8, "Life Flasks");
    classes.fake_finish();
    let fields = game::layout("Id:ref|string Name:ref|string", 8);
    q.tables.insert("ItemClasses", game::open_dat(classes.data, fields, 8));
    var stats = Fake {};
    stats.fake_init(8);
    stats.fake_row();
    stats.fake_text(0, 0, "unique_map_boss_class_of_rare_items_to_drop");
    stats.fake_finish();
    let ids = game::layout("Id:ref|string", 8);
    q.tables.insert("Stats", game::open_dat(stats.data, ids, 8));
    var mods = Fake {};
    mods.fake_init(32);
    for suffix, i in ["Amulets_", "Rings", "Wands"] {
        mods.fake_row();
        mods.fake_text(i, 0, str("DarkshrineDrop5Rare", suffix));
        if i == 1 { mods.fake_int(i, 12, 23); }
        if i == 2 { mods.fake_ref(i, 16, 0xfefefefe); }
    }
    mods.fake_finish();
    let columns = game::layout("Id:ref|string Stat2Min:int Stat2Max:int Stat2:ref|out", 8);
    q.tables.insert("Mods", game::open_dat(mods.data, columns, 8));
    check_lookup(t, q, "{0} Rare {1}", "mod_value_to_item_class 2", [5, 0], "5 Rare Amulets");
    check_lookup(t, q, "{0} Rare {1}", "mod_value_to_item_class 2", [5, 1], "5 Rare &lt;item class 1&gt;");
}

fn test_one_based_class(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "tests/fixtures/minimal_data", "", "English", 1, index };
    q.rules.insert("class_name", StatLookup { "class_name", "ItemClasses", "Name", "row", 1, "unknown" });
    q.rules.insert("required", StatLookup { "required", "ItemClasses", "Name", "row", 0, "" });
    check_lookup(t, q, "{0}", "class_name 1", [6], "Rings");
    check_lookup(t, q, "{0}", "class_name 1", [0], "unknown");
    check_lookup(t, q, "{0}", "class_name 1", [999999], "unknown");
    check_lookup_error(t, q, "required 1", -1, "no ItemClasses entry for -1");
}

fn check_lookup_error<T>(t: T&, q: Quantifiers&, modifiers: u8[:], value: i64, reason: u8[:]) {
    var labels:  game::StatLabel[>..] = [];
    var bytes:   u8[>..]              = [];
    var numeric: u8[>..]              = [];
    let error = q.lookup_slots(modifiers, [value], [value], labels, bytes, numeric);
    t.contains(error, reason);
    t.equal(labels.len, 0);
}

fn test_indexed_quantifiers(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "", "1.0.0.1", "English", 2, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    var wagers = Fake {};
    wagers.fake_init(12);
    for name, i in ["20 Regal Orbs", "A", "B"] {
        wagers.fake_row();
        wagers.fake_int(i, 0, if i == 0 { 54496 } else { 234 });
        wagers.fake_text(i, 4, name);
    }
    wagers.fake_finish();
    let fields = game::layout("HASH16:uint DisplayText:ref|string", 8);
    q.tables.insert("UltimatumWagerTypes", game::open_dat(wagers.data, fields, 8));
    var souls = Fake {};
    souls.fake_init(12);
    souls.fake_row();
    souls.fake_int(0, 0, 1);
    souls.fake_text(0, 4, "Steel");
    souls.fake_finish();
    let ids = game::layout("Unknown0:int Id:ref|string", 8);
    q.tables.insert("UniqueSoulEntrapment", game::open_dat(souls.data, ids, 8));
    q.tables.insert("SkillGemsForUniqueStat", default<game::Table>());
    check_lookup(t, q, "Sacrifice {0}", "ultimatum_wager_type_hash 1", [-11040], "Sacrifice 20 Regal Orbs");
    check_lookup(t, q, "Soulflame of {0}", "soul_entrapment_soul_name 1", [1], "Soulflame of Steel");
    check_lookup(t, q, "+{0} to all {1} Skills", "specific_skill 2", [2, 0], "+2 to all &lt;Skill Name&gt; Skills");
    check_lookup_error(t, q, "ultimatum_wager_type_hash 1", 123, "no UltimatumWagerTypes");
    check_lookup_error(t, q, "ultimatum_wager_type_hash 1", 234, "ambiguous");
}

fn test_mod_choices(t: Test&) {
    var index = storage::Index {};
    let q = Quantifiers { "", "1.0.0.1", "English", 2, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    var tiers = Fake {};
    var affinities = Fake {};
    tiers.fake_init(8);
    affinities.fake_init(28);
    for key, i in ["Lesser", "Medium", "Greater"] {
        tiers.fake_row();
        tiers.fake_text(i, 0, key);
        for name, j in ["Glacial", "Molten"] {
            let row = i * 2 + j;
            affinities.fake_row();
            affinities.fake_ref(row, 0, i);
            affinities.fake_int(row, 16, 2 - j);
            affinities.fake_text(row, 20, str(if i == 1 { "Moderate" } else { key }, " ", name, " Affinity"));
        }
    }
    tiers.fake_finish();
    affinities.fake_finish();
    let ids = game::layout("Id:ref|string", 8);
    let fields = game::layout("AffinityTier:ref|out Unknown0:int Id:ref|string", 8);
    q.tables.insert("AffinityTiers", game::open_dat(tiers.data, ids, 8));
    q.tables.insert("Affinities", game::open_dat(affinities.data, fields, 8));
    var mods = Fake {};
    var choices = Fake {};
    mods.fake_init(8);
    choices.fake_init(8);
    for name, i in ["Shrouded", "Hungering"] {
        mods.fake_row();
        mods.fake_text(i, 0, name);
        choices.fake_row();
        choices.fake_int(i, 0, 2 - i);
        choices.fake_int(i, 4, i);
    }
    mods.fake_finish();
    choices.fake_finish();
    let names = game::layout("Name:ref|string", 8);
    let rows = game::layout("Index:int ModsRow:int", 8);
    q.tables.insert("Mods", game::open_dat(mods.data, names, 8));
    q.tables.insert("IndexableMonsterMods", game::open_dat(choices.data, rows, 8));
    let affinity = "medium_affinity 1";
    let monster = "headhunter_indexable_monster_mod_name 1";
    check_lookup(t, q, "Grants {0}", affinity, [1], "Grants Moderate Molten Affinity");
    check_lookup(t, q, "Steal {0}", monster, [2], "Steal Shrouded");
    check_lookup(t, q, "Grants {0}", affinity, [1], "Grants a Moderate Affinity", [2]);
    check_lookup(t, q, "Steal {0}", monster, [1], "Steal a specific Monster Modifier", [2]);
    check_lookup_error(t, q, affinity, 3, "unknown choice");
    check_lookup(t, q, "{0}", "lesser_affinity 1", [1], "Lesser Molten Affinity");
    check_lookup(t, q, "{0}", "greater_affinity 1", [2], "Greater Glacial Affinity");
}

fn test_failed_lookup_retry(t: Test&) {
    var index = storage::Index {};
    let root = t.sandbox();
    let q = Quantifiers { root, "1.0.0.1", "English", 2, index };
    var paths: const u8[:][>..] = [];
    q.register(paths);
    let rule = "headhunter_indexable_monster_mod_name 1";
    check_lookup_error(t, q, rule, 1, "Cannot read Data/Balance/IndexableMonsterMods.datc64");
    t.equal(q.tables.count, 0);
    var mods = Fake {};
    mods.fake_init(8);
    mods.fake_row();
    mods.fake_text(0, 0, "Shrouded");
    mods.fake_finish();
    let names = game::layout("Name:ref|string", 8);
    q.tables.insert("Mods", game::open_dat(mods.data, names, 8));
    var choices = Fake {};
    choices.fake_init(8);
    for i in [1, 3] {
        choices.fake_row();
        choices.fake_int(choices.count - 1, 0, i);
    }
    choices.fake_finish();
    let fields = game::layout("Index:int ModsRow:int", 8);
    q.tables.insert("IndexableMonsterMods", game::open_dat(choices.data, fields, 8));
    for attempt in 2 {
        check_lookup_error(t, q, rule, 1, "incomplete choice index");
        t.equal(q.choice_text.len, 0);
        t.equal(q.choices[3].count, 0);
    }
}
