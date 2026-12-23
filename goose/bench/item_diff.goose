// Cross-check the graph against full PoE 2 item exports, not a filtered sample.
import game from "../game";
import profiling from "../profiling";
import std;
import dictionary;
import json;
import os;

fn quoted(text: u8[:]) -> u8[>..] {
    var result: u8[>..] = [];
    if text.len == 0 { result.append("null"); } else { json::format_string(result, text); }
    return result;
}

fn main() {
    let a = args();
    if a.len != 4 { abort("expected DIFF_TSV OLD_ITEM_EXPORT NEW_ITEM_EXPORT"); }
    var report: u8[>..] = []; var left: u8[>..] = []; var right: u8[>..] = [];
    if !read_file(a[1], report) || !read_file(a[2], left) || !read_file(a[3], right) { abort("cannot read item comparison inputs"); }
    var old = profiling::ItemDrafts {}; var now = profiling::ItemDrafts {};
    if !old.index_items(left) || !now.index_items(right) { abort("invalid or duplicate PoE 2 item drafts"); }
    // The profiler writes canonical JSON strings. Compare in that encoding.
    var candidates = dictionary<const u8[:], bool> {};
    var complete = false;
    for line in split(report, '\n') {
        if starts_with(line, "diff_summary\t") { complete = true; }
        if !starts_with(line, "review_item\t") { continue; }
        let fields = split(line, '\t');
        if fields.len != 5 || !candidates.insert(fields[3], true) { abort("invalid or duplicate review item"); }
    }
    if !complete { abort("missing diff summary"); }
    var added = 0; var edited = 0; var removed = 0; var missed = 0; var unchanged = 0;
    for id in now.ids {
        let current = now.pages.get(id);
        guard current else { abort("missing current draft"); }
        let previous = old.pages.get(id);
        let key = quoted(id);
        let predicted = candidates.contains(key);
        if previous && previous == current {
            if predicted { unchanged++; }
            continue;
        }
        if !predicted { missed++; }
        if previous { edited++; } else { added++; }
        print("draft\t", if previous { "edited" } else { "added" }, "\t", if predicted { "predicted" } else { "missed" },
              "\t", key, "\t", if previous { quoted(previous) } else { str("null") }, "\t", quoted(current));
    }
    for id in old.ids {
        if now.pages.contains(id) { continue; }
        let previous = old.pages.get(id);
        guard previous else { abort("missing historical draft"); }
        removed++;
        print("draft\tremoved\t-\t", quoted(id), "\t", quoted(previous), "\tnull");
    }
    print("render_summary\told\t", old.ids.len, "\tnew\t", now.ids.len, "\tadded\t", added, "\tedited\t", edited,
          "\tremoved\t", removed, "\tmissed\t", missed, "\tpredicted_unchanged\t", unchanged,
          "\tnot_rendered\t", candidates.count - unchanged - added - edited + missed);
}
