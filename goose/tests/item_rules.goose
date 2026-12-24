import knowledge from "../knowledge";
import profiling from "../profiling";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import dictionary;
import regex;
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn test_item_exclusions(t: Test&) {
    var first = dictionary<const u8[:], bool> {};
    var second = dictionary<const u8[:], bool> {};
    var compiled: regex::Regex[>..] = [];
    var patterns = dictionary<const u8[:], regex::Regex?> {};
    var first_patterns = dictionary<const u8[:], regex::Regex?> {};
    exclusions(first, compiled, first_patterns, false, true);
    exclusions(second, compiled, patterns, false);
    var rows: (const u8[:])[>..] = [];
    for line in split(embed_file("fixtures/item-selection.tsv"), '\n') {
        if line.len > 0 { rows.push(line); }
    }
    t.truth(rows.len >= 54);
    t.cases(rows.len) { index =>
        let line = rows[index];
        let fields = split(line, '\t');
        let id = str("Metadata/Items/", fields[1]);
        let hidden = if fields[0] == "1" { excluded_item(fields[2], id, false, first, first_patterns) } else { excluded_item(fields[2], id, false, second, patterns) };
        t.equal(hidden, fields[3] == "1");
    };
}
