import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import patch_report from "../patch_report";
import os;
import std;

// Rows share one append-only arena; the returned ranges own no data.
struct Report { start: i64 = 0, end: i64 = 0 }
fn collect<F>(buffer: u8[>..]&) -> Report {
    let start = buffer.len; F(buffer); return Report { start, buffer.len };
}
fn view(r: Report, buffer: u8[:]) -> u8[:] { return buffer[r.start..r.end]; }
fn main() {
    let a = args();
    if a.len < 6 || a.len > 12 || a.len == 11 { abort("explore OLD_PATCH OLD_FACTS NEW_PATCH NEW_FACTS OUTPUT_PREFIX [ARTICLES_TSV [VERSION_SNAPSHOT_JSON [OBSERVATIONS_TSV [PROSE_TSV [OLD_SUGGESTIONS NEW_SUGGESTIONS]]]]] (use - to omit optional inputs)"); }
    var right = str(""); var overlay = profiling::Facts {};
    var delta = str("side\tcount\tentity\tproperty\ttarget_or_literal\n");
    var impact = str("side\thops\tdependent\tvia\n");
    var reports = str(""); var roster = str("");
    var patterns = Report {}; var art = Report {}; var claims = Report {};
    var pairs = Report {}; var matrix = Report {}; var transitions = Report {};
    var observations = Report {}; var editorial = Report {}; var integrity = Report {};
    var suggested = Report {}; var queue = Report {};
    var sizes: i64[4] = [0; 4];
    fn save(suffix: u8[:], contents: u8[:]) {
        if !write_file(str(a[5], suffix), contents) { abort(suffix); }
    }

    // Build all reports before publishing, then release the graph state.
    block {
        var left = str("");
        var g = profiling::Graph {}; var h = profiling::Graph {};
        var old = profiling::Snapshot { g }; var now = profiling::Snapshot { h };
        if !read_file(a[2], left) || !read_file(a[4], right) { abort("snapshot"); }
        var articles = str("");
        if a.len >= 7 && a[6] != "-" {
            if !read_file(a[6], articles) || !overlay.article_facts(articles) { abort(a[6]); }
        }
        if !old.load_facts(left, overlay.rows) || !now.load_facts(right, overlay.rows) { abort("invalid graph"); }
        block {
            var previous_paths = profiling::Paths {}; var current_paths = profiling::Paths {};
            if articles.len > 0 {
                old.differences(now, "removed", delta, impact, previous_paths);
                now.differences(old, "added", delta, impact, current_paths);
            } else {
                old.differences(now, "removed", delta, impact);
                now.differences(old, "added", delta, impact);
            }
            patterns = collect(reports) { out => profiling::change_groups(old, now, delta, out); };
            var bullets = str(""); var rev: i64 = 0;
            if a.len >= 8 && a[7] != "-" {
                var raw = str(""); if !read_file(a[7], raw) { abort(a[7]); }
                rev = profiling::version_bullets(raw, a[3], bullets);
                if rev <= 0 { abort("missing or mismatched release notes"); }
            }
            art = collect(reports) { out => profiling::article_paths(articles, old, now, previous_paths, current_paths, bullets, rev, out); };
            claims = collect(reports) { out => profiling::note_checks(old, now, bullets, rev, out); };
        }
        // Return the completed article/impact analysis' scratch pages before
        // allocating support and context matrices.
        trim_memory();
        var old_matrix = Report {};
        var actors = profiling::SupportContexts {}; var previous = profiling::SupportContexts {};
        block {
            var before = profiling::SupportMatrix {}; var current = profiling::SupportMatrix {};
            previous.index_roster(old, before); actors.index_roster(now, current);
            before.matrix_codes(old, previous); current.matrix_codes(now, actors);
            pairs = collect(reports) { out => profiling::support_changes(old, before, now, current, out, roster); };
            old_matrix = collect(reports) { out => before.matrix_tsv(old, out); };
            matrix = collect(reports) { out => current.matrix_tsv(now, out); };
        }
        actors.context_codes(now); previous.context_codes(old);
        transitions = collect(reports) { out => profiling::context_changes(old, previous, now, actors, out); };
        let plan = collect(reports) { out => profiling::playtest_plan(a[3], transitions.view(reports), out); };
        observations = collect(reports) { out =>
            var tests = str("");
            if a.len >= 9 && a[8] != "-" && (!read_file(a[8], tests) || tests.len == 0) { abort(a[8]); }
            if !actors.observations(now, a[3], tests, out) { abort("Invalid observations: check patch, skill and support IDs, context and evidence"); }
        };
        block {
            var prose = str("");
            if a.len >= 10 && a[9] != "-" {
                if !read_file(a[9], prose) || prose.len == 0 { abort(a[9]); }
            }
            editorial = collect(reports) { out =>
                if !profiling::editor_checks(old, previous, now, actors, articles, prose, out) { abort("Invalid prose or mismatched wiki revision"); }
            };
            integrity = collect(reports) { out => profiling::mechanic_checks(old, now, actors, delta, prose, out); };
        }
        var prior_list = Report {};
        if a.len == 12 {
            var source = str("");
            prior_list = collect(reports) { out =>
                if !read_file(a[10], source) || !profiling::client_checks(old, previous, a[1], source, out) { abort(a[10]); }
            };
            source.clear();
            suggested = collect(reports) { out =>
                if !read_file(a[11], source) || !profiling::client_checks(now, actors, a[3], source, out) { abort(a[11]); }
            };
            save(".client-old.tsv", prior_list.view(reports)); save(".client-new.tsv", suggested.view(reports));
        }
        queue = collect(reports) { out => profiling::review_queue(editorial.view(reports), prior_list.view(reports), suggested.view(reports), out); };
        save(".review.tsv", queue.view(reports));
        save(".integrity.tsv", integrity.view(reports));
        save(".context-changes.tsv", transitions.view(reports)); save(".editor.tsv", editorial.view(reports));
        save(".playtest.tsv", plan.view(reports)); save(".observations.tsv", observations.view(reports));
        block { var shortlist = str(""); profiling::priorities(transitions.view(reports), shortlist); save(".priorities.tsv", shortlist); }
        save(".supports-old.tsv", old_matrix.view(reports));
        block { var contexts = str(""); actors.context_matrix(now, contexts); save(".contexts.tsv", contexts); }
        save(".supports-new.tsv", matrix.view(reports));
        save(".supports.tsv", pairs.view(reports)); save(".patterns.tsv", patterns.view(reports)); save(".articles.tsv", art.view(reports));
        save(".supports-roster.tsv", roster);
        save(".claims.tsv", claims.view(reports));
        save(".changes.tsv", delta); save(".impact.tsv", impact);
        sizes = [old.names.len, g.edges.len, now.names.len, h.edges.len];
    }
    // Rendering needs only the current facts and the completed report bytes.
    trim_memory();

    let head, tail, found = split_once(embed_file("explore.html"), "<!--graph-->"); if !found { abort("template"); }
    let path = str(a[5], ".html");
    var html = str(head);
    patch_report::escape(html, a[1]); html.append(" → "); patch_report::escape(html, a[3]);
    html.append("</span></header>");
    if !write_file(path, html) { abort(".html"); } html.clear();
    fn flush() {
        if !append_file(path, html) { abort(".html"); }
        html.clear();
    }
    // Bound the escaping scratch even when one table is as large as the snapshot.
    fn escaped(data: u8[:]) {
        let chunk = 128 * 1024;
        var offset = 0;
        while offset < data.len {
            let end = min(offset + chunk, data.len);
            patch_report::escape(html, data[offset..end]);
            if html.len >= chunk { flush(); }
            offset = end;
        }
    }
    fn section(id: u8[:], contents: u8[:]) {
        format(html, "<pre hidden id=", id, ">");
        escaped(contents); html.append("</pre>");
    }
    html.append("<pre hidden id=facts>");
    escaped(right);
    if overlay.rows.len > 0 { html.push('\n'); escaped(overlay.rows); }
    html.append("</pre>");
    section("delta", delta); section("impact", impact);
    section("articles", art.view(reports)); section("claims", claims.view(reports)); section("patterns", patterns.view(reports));
    section("matrix", matrix.view(reports)); section("pairs", pairs.view(reports)); section("roster", roster); section("queue", queue.view(reports));
    html.append("<pre hidden id=client>");
    each_split(suggested.view(reports), '\n') { row =>
        if find(row, "\tReview\t") >= 0 { escaped(row); html.push('\n'); }
    };
    html.append("</pre>");
    section("editorial", editorial.view(reports)); section("signals", integrity.view(reports)); section("contexts", transitions.view(reports)); section("observed", observations.view(reports));
    html.append(tail); flush();
    print("prior nodes ", sizes[0], " links ", sizes[1], "; current nodes ", sizes[2], " links ", sizes[3]);
}
