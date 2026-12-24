import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import patch_report from "../patch_report";
import os;
import std;

fn main() {
    let a = args();
    if a.len != 6 { abort("explore OLD_PATCH OLD_FACTS NEW_PATCH NEW_FACTS OUTPUT_PREFIX"); }
    var left = str(""); var right = str("");
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    if !read_file(a[2], left) || !old.load_facts(left) { abort(a[2]); }
    if !read_file(a[4], right) || !now.load_facts(right) { abort(a[4]); }
    var delta = str("side\tcount\tentity\tproperty\ttarget_or_literal\n");
    var impact = str("side\thops\tdependent\tvia\n");
    old.differences(now, "removed", delta, impact);
    now.differences(old, "added", delta, impact);
    let head, tail, found = split_once(embed_file("explore.html"), "<!--graph-->"); if !found { abort("template"); }
    var html = str(head);
    patch_report::escape(html, a[1]); html.append(" → "); patch_report::escape(html, a[3]);
    html.append("</span></header><pre hidden id=facts>"); patch_report::escape(html, right);
    html.append("</pre><pre hidden id=delta>"); patch_report::escape(html, delta);
    html.append("</pre><pre hidden id=impact>"); patch_report::escape(html, impact);
    html.append("</pre>"); html.append(tail);
    if !write_file(str(a[5], ".changes.tsv"), delta) || !write_file(str(a[5], ".impact.tsv"), impact) || !write_file(str(a[5], ".html"), html) { abort(a[5]); }
    print("prior nodes ", old.names.len, " links ", g.edges.len, "; current nodes ", now.names.len, " links ", h.edges.len);
}
