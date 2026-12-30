import knowledge from "../knowledge";
import profiling from "../profiling";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import std;
import json;
import testing;
import .removals_helpers;

fn retired_pages(t: Test&) { retired_pages(t); }

fn removal_fixture(t: Test&) {
    var rows: const u8[:][>..] = [];
    for line in split(embed_file("fixtures/removals.jsonl"), '\n') {
        if line.len > 0 { rows.push(line); }
    }
    var tests = 0;
    t.each(rows) { line =>
        var doc:     json::Node[>..] = [];
        var decoded: u8[>..]         = [];
        let root, err = json::parse(line, doc, decoded);
        guard root else { t.check(false, err); }
        let article = field(root, "article");
        let name = field(root, "name");
        let accepted, ok = json::as_bool(json::member(root, "accepted"));
        if !ok || has_removal_note(article, "0.3.0", name) != accepted || has_removal_note(article, "0.2.0", name) { t.check(false, line); }
        if accepted {
            if has_removal_note(str(article, "\n{{Version history table row|0.4.0|\n* Reintroduced.\n}}"), "0.3.0", name) || has_removal_note(str("<!--", article, "-->"), "0.3.0", name) { t.check(false, line); }
        }
        tests++;
    };
    t.check(tests >= 22);
}
