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
            var labels: game::StatLabel[>..] = [];
            var bytes: u8[>..] = [];
            var numeric: u8[>..] = [];
            q.lookup_slots("double 1 alternate_tree_version_keystone 3 1 4", low, high, labels, bytes, numeric);
            let text, ok = game::render_stat("{0}: {2}", numeric, low, high, false, 0, false, labels);
            t.truth(ok);
            t.equal(text, expected);
        };
    }
}

fn check_lookup<T>(t: T&, q: Quantifiers&, template: u8[:], modifiers: u8[:], values: i64[:], expected: u8[:]) {
    var labels: game::StatLabel[>..] = [];
    var bytes: u8[>..] = [];
    var numeric: u8[>..] = [];
    q.lookup_slots(modifiers, values, values, labels, bytes, numeric);
    let text, ok = game::render_stat(template, numeric, values, [], false, 0, false, labels);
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
