import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import release from "../release";
import source from "../source";
import gems from "../gems";
import main from "..";
import testing from "../../tools/vendor/goose-test/testing";

fn test_first_game_editorial_identity(t: Test&) {
    var ids = ItemTitles {}; ids.article_rules(true);
    var display = str(""); var page = str(""); var icon = str("");
    t.equal(ids.article_identity("Metadata/Items/Rings/Ring12", "Two-Stone Ring", true, display, page, icon, true), true);
    t.equal(page[..], "Two-Stone Ring (ruby and topaz)"); t.equal(display[..], "Two-Stone Ring");
    t.equal(icon[..], page[..]); display.clear(); page.clear(); icon.clear();
    t.equal(ids.article_identity("Metadata/Items/Gems/SkillGemArcaneCloak", "Arcane Cloak", true, display, page, icon, true), true);
    t.equal(icon[..], "Arcane Cloak");
}
