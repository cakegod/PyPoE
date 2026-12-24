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
import testing from "../../../tools/vendor/goose-test/testing";

fn test_browser_drafts(t: Test&) {
    var data: u8[>..] = [];
    browser_string(data, "</script>\n\"θ\"");
    t.equal(data[..], "\"\\u003c/script>\\n\\\"θ\\\"\"");
    let page = browser_page();
    t.contains(page, "{{Item\\n|name = Widowhail\\n");
    t.contains(page, "The Dancing Mirage");
    t.contains(page, "Vow of Naoma");
    t.contains(page, "Review before publishing");
}

fn test_browser_sources(t: Test&) {
    var data: u8[>..] = [];
    browser_row(data, "Ice Nova", "Active Skill Gem", "Nova", "Check <level>", "{{Item}}", "Ice Nova - review.wiki");
    t.contains(data, "Check \\u003clevel>");
    t.contains(data, "{{Item}}\\n");
    t.contains(data, "Ice Nova - review.wiki");
}
