import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import patch_report from "../patch_report";
import os;
import std;

fn main() {
    let a = args();
    if a.len < 6 || a.len > 12 || a.len == 11 { abort("explore OLD_PATCH OLD_FACTS NEW_PATCH NEW_FACTS OUTPUT_PREFIX [ARTICLES_TSV [VERSION_SNAPSHOT_JSON [OBSERVATIONS_TSV [PROSE_TSV [OLD_SUGGESTIONS NEW_SUGGESTIONS]]]]] (use - to omit optional inputs)"); }
    var left = str(""); var right = str("");
    var g = profiling::Graph {}; var h = profiling::Graph {};
    var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
    if !read_file(a[2], left) || !read_file(a[4], right) { abort("snapshot"); }
    var articles = str("");
    if a.len >= 7 && a[6] != "-" {
        var overlay = profiling::Facts {};
        if !read_file(a[6], articles) || !overlay.article_facts(articles) { abort(a[6]); }
        left.push('\n'); right.push('\n'); left.append(overlay.rows); right.append(overlay.rows);
    }
    if !old.load_facts(left) || !now.load_facts(right) { abort("invalid graph"); }
    var delta = str("side\tcount\tentity\tproperty\ttarget_or_literal\n");
    var impact = str("side\thops\tdependent\tvia\n");
    var focus = str("");
    old.differences(now, "removed", delta, impact, focus);
    now.differences(old, "added", delta, impact, focus);
    var patterns = str(""); profiling::change_groups(old, now, delta, patterns);
    var bullets = str(""); var rev: i64 = 0;
    if a.len >= 8 && a[7] != "-" {
        var raw = str(""); if !read_file(a[7], raw) { abort(a[7]); }
        rev = profiling::version_bullets(raw, a[3], bullets);
        if rev <= 0 { abort("missing or mismatched release notes"); }
    }
    var report = str(""); profiling::article_paths(articles, impact, bullets, rev, report, focus);
    var claims = str(""); profiling::note_checks(old, now, bullets, rev, claims);
    var before = profiling::SupportMatrix {}; var current = profiling::SupportMatrix {};
    before.build_matrix(old); current.build_matrix(now);
    var pairs = str(""); var roster = str(""); profiling::support_changes(old, before, now, current, pairs, roster);
    var actors = profiling::SupportContexts {}; actors.index_contexts(now);
    var previous = profiling::SupportContexts {}; previous.index_contexts(old);
    var transitions = str(""); profiling::context_changes(old, previous, now, actors, transitions);
    var plan = str(""); profiling::playtest_plan(a[3], transitions, plan);
    var tests = str(""); var observations = str("");
    if a.len >= 9 && a[8] != "-" && (!read_file(a[8], tests) || tests.len == 0) { abort(a[8]); }
    if !actors.observations(now, a[3], tests, observations) { abort("Invalid observations: check patch, skill and support IDs, context and evidence"); }
    var prose = str(""); var editorial = str("");
    if a.len >= 10 && a[9] != "-" {
        if !read_file(a[9], prose) || prose.len == 0 { abort(a[9]); }
    }
    if !profiling::editor_checks(old, previous, now, actors, articles, prose, editorial) { abort("Invalid prose or mismatched wiki revision"); }
    var integrity = str(""); profiling::mechanic_checks(old, now, actors, delta, prose, integrity);
    var matrix = str(""); before.matrix_tsv(old, matrix);
    fn save(suffix: u8[:], contents: u8[:]) {
        if !write_file(str(a[5], suffix), contents) { abort(suffix); }
    }
    var prior_list = str(""); var suggested = str("");
    if a.len == 12 {
        var source = str("");
        if !read_file(a[10], source) || !profiling::client_checks(old, previous, a[1], source, prior_list) { abort(a[10]); }
        source.clear();
        if !read_file(a[11], source) || !profiling::client_checks(now, actors, a[3], source, suggested) { abort(a[11]); }
        save(".client-old.tsv", prior_list); save(".client-new.tsv", suggested);
    }
    var queue = str(""); profiling::review_queue(editorial, prior_list, suggested, queue);
    save(".review.tsv", queue);
    save(".integrity.tsv", integrity);
    save(".context-changes.tsv", transitions); save(".editor.tsv", editorial);
    save(".playtest.tsv", plan); save(".observations.tsv", observations);
    save(".supports-old.tsv", matrix);
    matrix.clear(); actors.context_matrix(now, matrix); save(".contexts.tsv", matrix);
    matrix.clear(); current.matrix_tsv(now, matrix); save(".supports-new.tsv", matrix);
    save(".supports.tsv", pairs); save(".patterns.tsv", patterns); save(".articles.tsv", report);
    save(".supports-roster.tsv", roster);
    save(".claims.tsv", claims);
    let head, tail, found = split_once(embed_file("explore.html"), "<!--graph-->"); if !found { abort("template"); }
    var html = str(head);
    patch_report::escape(html, a[1]); html.append(" → "); patch_report::escape(html, a[3]);
    html.append("</span></header><pre hidden id=facts>"); patch_report::escape(html, right);
    html.append("</pre><pre hidden id=delta>"); patch_report::escape(html, delta);
    html.append("</pre><pre hidden id=impact>"); patch_report::escape(html, impact);
    html.append("</pre><pre hidden id=articles>"); patch_report::escape(html, report);
    html.append("</pre><pre hidden id=claims>"); patch_report::escape(html, claims);
    html.append("</pre><pre hidden id=patterns>"); patch_report::escape(html, patterns);
    html.append("</pre><pre hidden id=matrix>"); patch_report::escape(html, matrix);
    html.append("</pre><pre hidden id=pairs>"); patch_report::escape(html, pairs);
    html.append("</pre><pre hidden id=roster>"); patch_report::escape(html, roster);
    html.append("</pre><pre hidden id=queue>"); patch_report::escape(html, queue);
    html.append("</pre><pre hidden id=client>");
    for row in split(suggested, '\n') {
        if find(row, "\tReview\t") >= 0 { patch_report::escape(html, row); html.push('\n'); }
    }
    html.append("</pre><pre hidden id=editorial>"); patch_report::escape(html, editorial);
    html.append("</pre><pre hidden id=signals>"); patch_report::escape(html, integrity);
    html.append("</pre><pre hidden id=contexts>"); patch_report::escape(html, transitions);
    html.append("</pre><pre hidden id=observed>"); patch_report::escape(html, observations);
    html.append("</pre>"); html.append(tail);
    save(".changes.tsv", delta); save(".impact.tsv", impact); save(".html", html);
    print("prior nodes ", old.names.len, " links ", g.edges.len, "; current nodes ", now.names.len, " links ", h.edges.len);
}
