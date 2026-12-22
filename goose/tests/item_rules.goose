import main from "..";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import dictionary;
import regex;
import std;

fn main() {
    var first = dictionary<const u8[:], bool> {};
    var second = dictionary<const u8[:], bool> {};
    var compiled: regex::Regex[>..] = [];
    var patterns = dictionary<const u8[:], regex::Regex?> {};
    var first_patterns = dictionary<const u8[:], regex::Regex?> {};
    exclusions(first, compiled, first_patterns, false, true);
    exclusions(second, compiled, patterns, false);
    var count = 0;
    for line in split(embed_file("../../.cache/goose/item-selection.tsv"), '\n') {
        if line.len == 0 { continue; }
        let fields = split(line, '\t');
        let id = str("Metadata/Items/", fields[1]);
        let hidden = if fields[0] == "1" { excluded_item(fields[2], id, false, first, first_patterns) } else { excluded_item(fields[2], id, false, second, patterns) };
        if hidden != (fields[3] == "1") { abort(line); }
        count++;
    }
    if count < 54 { abort("missing exclusion cases"); }
}
