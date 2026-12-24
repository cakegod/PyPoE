// Build the complete page before writing anything: reject incomplete replays.
import patch_report from "../patch_report";
import os;
import std;
import json;

fn main() {
    let a = args();
    if a.len < 7 || a.len > 10 { abort("expected OLD_PATCH NEW_PATCH ITEM_TSV MOD_TSV PASSIVE_TSV GEM_TSV [PREDICTIONS_TSV [NEW_AUDIT_TSV [SEMANTIC_TSV]]]"); }
    let head, tail, found = split_once(embed_file("patch_report.html"), "<!--report-->");
    if !found { abort("missing report template marker"); }
    var page: u8[>..] = [];
    page.append(head);
    page.append("<h1>"); patch_report::escape(page, a[1]); page.append(" → "); patch_report::escape(page, a[2]); page.append("</h1></header>");
    for topic, i in ["Items", "Modifiers", "Passives", "Gems"] {
        var text: u8[>..] = [];
        if !read_file(a[3 + i], text) || !patch_report::section(page, topic, text) { abort(str("Invalid or incomplete comparison: ", a[3 + i])); }
    }
    if a.len >= 9 {
        var audit: u8[>..] = [];
        if !read_file(a[8], audit) || !patch_report::correctness(page, a[2], audit) { abort("Invalid correctness audit"); }
    }
    if a.len == 10 {
        var semantic: u8[>..] = [];
        if !read_file(a[9], semantic) || !patch_report::semantics(page, a[2], semantic) { abort("Invalid gem descriptions audit"); }
    }
    if a.len >= 8 {
        var text: u8[>..] = [];
        if !read_file(a[7], text) || !patch_report::explorer(page, text) { abort("Invalid review graph"); }
    }
    page.append(tail);
    print(page);
}
