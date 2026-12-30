import knowledge from "../../knowledge";
import profiling from "../../profiling";
import std;
import main from "../..";
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import release from "../../release";
import source from "../../source";
import testing;

fn browser_drafts(t: Test&) {
    var data: u8[>..] = [];
    browser_string(data, "</script>\n\"θ\"");
    t.equal(data[..], "\"\\u003c/script>\\n\\\"θ\\\"\"");
    let page = browser_page();
    t.check(find(page, "{{Item\\n|name = Widowhail\\n") >= 0);
    t.check(find(page, "The Dancing Mirage") >= 0);
    t.check(find(page, "Vow of Naoma") >= 0);
    t.check(find(page, "Review before publishing") >= 0);
}

fn browser_sources(t: Test&) {
    var data: u8[>..] = [];
    browser_row(data, "Ice Nova", "Active Skill Gem", "Nova", "Check <level>", "{{Item}}", "Ice Nova - review.wiki");
    t.check(find(data, "Check \\u003clevel>") >= 0);
    t.check(find(data, "{{Item}}\\n") >= 0);
    t.check(find(data, "Ice Nova - review.wiki") >= 0);
}
