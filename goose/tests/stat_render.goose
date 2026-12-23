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
