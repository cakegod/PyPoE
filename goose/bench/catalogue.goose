import knowledge from "../knowledge";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import profiling from "../profiling";
import patch_report from "../patch_report";
import std;
import os;
import dictionary;

// Key-to-row chains borrow the input, without materializing per-key lists.
// Build in reverse so a lookup visits rows in their original order.
struct RowLink { row: i32, next: i32 }
root struct RowIndex {
    heads: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    links: RowLink[>..]                 = [],
}
fn index_row(index: RowIndex&, key: u8[:], row: i64) {
    if row < 0 || row > 2147483647 || index.links.len >= 2147483647 { abort("catalogue index limit"); }
    let head = index.heads.get(key);
    index.links.push(RowLink { row as i32, if head { head } else { -1 } });
    index.heads.insert(key, (index.links.len - 1) as i32);
}
fn each_row<F>(index: RowIndex&, key: u8[:]) {
    let head = index.heads.get(key); guard head else { return; }
    var i = head;
    while i >= 0 { let link = index.links[i]; F(link.row); i = link.next; }
}
struct SourceRow { line: const u8[:], target: const u8[:], kind: const u8[:], source_id: const u8[:], via: const u8[:] }
root struct CatalogueInputs {
    variants: RowIndex&,
    routes:   RowIndex&, route_rows: const u8[:][>..] = [],
    sources:  RowIndex&, source_rows: SourceRow[>..]  = [],
}
fn index_inputs(input: CatalogueInputs&, drafts: profiling::ItemDrafts&, routes: u8[:], sources: u8[:]) {
    for j in drafts.ids.len {
        let i = drafts.ids.len - 1 - j;
        let item, variant, ok = split_once(drafts.ids[i], '#');
        if ok { input.variants.index_row(item, i); }
    }
    let acquisition = split(routes, '\n');
    for j in acquisition.len {
        let line = acquisition[acquisition.len - 1 - j];
        let label, values, ok = split_once(line, '\t'); if !ok { continue; }
        let gem, rest, valid = split_once(values, '\t'); if !valid { continue; }
        let name, info, found = split_once(rest, '\t'); if !found { continue; }
        let route, extra, present = split_once(info, '\t');
        input.routes.index_row(gem, input.route_rows.len); input.route_rows.push(route);
    }
    let links = split(sources, '\n');
    for j in links.len {
        let i = links.len - 1 - j; let line = links[i];
        let target, info, ok = split_once(line, '\t'); if !ok { continue; }
        let kind, rest, valid = split_once(info, '\t'); if !valid { continue; }
        let source_id, via, more = split_once(rest, '\t');
        let row = input.source_rows.len;
        input.source_rows.push(SourceRow { line, target, kind, source_id, via });
        for k, n in [target, source_id, via] {
            if n == 1 && source_id == target { continue; }
            if n == 2 && (via == target || via == source_id) { continue; }
            input.sources.index_row(k, row);
        }
    }
}
// The same row can match multiple axes. Collect the union in stream order,
// including monster rows for a commanded effect. The caller still verifies
// membership and the command-before-monster ordering of each row.
fn collect_sources(input: CatalogueInputs&, key: u8[:], skill: u8[:], metadata: u8[:], selected: i32[>..]&) {
    let keys: const u8[:][3] = [key, skill, metadata];
    for k in keys { input.sources.each_row(k) { row => selected.push(row); }; }
    let direct = selected.len; var commands: const u8[:][>..] = [];
    for i in direct {
        let row = input.source_rows[selected[i]];
        if row.source_id == key && row.kind == "minion command" && !contains(commands, row.target) {
            commands.push(row.target);
            input.sources.each_row(row.target) { hit => selected.push(hit); };
        }
    }
    sort(selected) { a, b => a > b };
}

// Resolve a snapshot by explicit metadata and skill ID, never by display name.
root struct Catalogue {
    groups:   dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    queue:    u8[>..]                              = [], cards: u8[>..] = [], effects: u8[>..] = [],
    uniques:  dictionary<const u8[:], bool>        = dictionary<const u8[:], bool> {},
    internal: u8[>..]                              = [], actors: u8[>..] = [],
    grants:   u8[>..]                              = [],
    articles: u8[>..]                              = [], prose: u8[>..] = [],
    seen:     bool[>..]                            = [],
    text:     u8[>..]                              = [], holds: u8[>..] = [],
    numbers:  u8[>..]                              = [], tables: u8[>..] = [],
    html:     u8[>..]                              = [], log: u8[>..] = [], fields: u8[>..] = [],
    total:    i64                                  = 0, compared: i64 = 0, changes: i64 = 0, reordered: i64 = 0,
}

fn compare_page(c: Catalogue&, index: profiling::ItemDrafts&, prior: profiling::ItemDrafts&, title: u8[:], rev: i64, raw: u8[:], patch: u8[:], inputs: CatalogueInputs&) {
    c.total++;
    fn status(label: u8[:]) { format(c.log, title, "\t", rev, "\t", label, "\n"); }
    if rev == 0 { status("missing or outside main namespace"); return; }
    // Inventory literal article tables only. A candidate is not an edit instruction.
    var rows = 0; var inside = false; var header = str("");
    for raw_line in split(raw, '\n') {
        let line = trim(raw_line);
        if starts_with(line, "{|") { inside = true; rows = 0; header = str(""); }
        else if inside && starts_with(line, "!") && header.len < 240 {
            for ch in line { if ch != '\t' && ch != '\r' { header.push(ch); } }
        } else if inside && starts_with(line, "|-") { rows++; }
        else if inside && starts_with(line, "|}") {
            if rows >= 3 && header.len > 0 { format(c.tables, title, "\t", rev, "\t", rows, "\t", header, "\n"); }
            inside = false;
        }
    }
    if starts_with(raw, "#REDIRECT") || starts_with(raw, "#redirect") { status("redirect"); return; }
    var live: GemField[>..] = [];
    var after = 0; let error = project_item_article(raw, live, false, after);
    if error.len > 0 { status("unparsed"); return; }
    let id = gem_value(live, "metadata_id"); let base = gem_value(live, "base_item_id");
    let skill = gem_value(live, "skill_id"); let variant = gem_value(live, "gem_effect_id");
    if (id.len == 0) == (base.len == 0) || skill.len == 0 || !skill_gem_class(gem_value(live, "class_id")) { status("identity missing"); return; }
    let metadata = if id.len > 0 { id } else { base };
    var selected = -1; var ambiguous = false;
    inputs.variants.each_row(metadata) { i =>
        if !ambiguous {
            let key = index.ids[i];
            let item, effect, ok = split_once(key, '#');
            if variant.len == 0 || effect == variant {
                let page = index.pages.get(key); guard page else { abort(key); }
                var f = profiling::DraftFields {}; if !f.parse_fields(page) { abort(key); }
                let granted = f.values.get("skill_id");
                if granted && granted[..] == skill {
                    if selected >= 0 { ambiguous = true; } else { selected = i; }
                }
            }
        }
    };
    if ambiguous { status("ambiguous variant"); return; }
    if selected < 0 { status("no matching variant"); return; }
    let key = index.ids[selected]; let draft = index.pages.get(key); guard draft else { abort(key); }
    var fresh: GemField[>..] = [];
    if project_item_article(draft, fresh, true).len > 0 { abort(key); }
    if gem_value(live, "class_id") != gem_value(fresh, "class_id") { status("class mismatch"); return; }
    if gem_value(live, "gem_format") != gem_value(fresh, "gem_format") { status("different progression format"); return; }
    c.seen[selected] = true; c.compared++;
    var old = profiling::DraftFields {};
    if prior.ids.len > 0 {
        let saved = prior.pages.get(key);
        if saved && !old.parse_fields(saved) { abort(key); }
    }
    let hold = article_hold(live, raw, title);
    format(c.articles, title, "\t", rev, "\t", key, "\t", hold, "\n");
    var offset = 0; for ch in raw[..after] { if ch == '\n' { offset++; } }
    profiling::editor_statements(raw[after..], offset, title, rev, key, hold, gem_value(live, "name"), patch, c.prose);
    fn enqueue(priority: u8[:], field: u8[:], before: u8[:], after: u8[:], why: u8[:]) {
        if priority.len == 0 || hold.len > 0 || before.len == 0 || after.len == 0 || !queue_edit(field, before, after) { return; }
        let from = str("|", field, " = ", before); let to = str("|", field, " = ", after);
        fn multiline(v: u8[:]) -> bool { return find(v, "\n") >= 0 || find(v, "\r") >= 0 || find(v, "\t") >= 0; }
        if multiline(from) || multiline(to) || multiline(why) { return; }
        format(c.queue, priority, "\t", title, "\t", rev, "\t", key, "\t", why, "\t", from, "\t", to, "\n");
        format(c.cards, "<tr class=", priority, "><td>", priority, "<td><a href='https://www.poe2wiki.net/index.php?oldid=", rev, "'>");
        patch_report::escape(c.cards, title); format(c.cards, " · ", rev, "</a><td>");
        patch_report::escape(c.cards, why); c.cards.append("<td><code>"); patch_report::escape(c.cards, from);
        c.cards.append("</code><td><code>"); patch_report::escape(c.cards, to); c.cards.append("</code></tr>");
    }
    var evidence = str("");
    let summary = profiling::visible_quality(gem_value(live, "stat_text"));
    let first = profiling::visible_quality(gem_value(live, "level1_stat_text"));
    let last = profiling::visible_quality(gem_value(live, "level20_stat_text"));
    fn check(rule: u8[:], result: u8[:], detail: u8[:]) {
        if result.len == 0 { return; }
        format(c.internal, title, "\t", rev, "\t", rule, "\t", result, "\t", hold, "\t");
        for ch in detail { c.internal.push(if ch == '\n' || ch == '\t' || ch == '\r' { ' ' } else { ch }); }
        c.internal.push('\n');
        if result == "Mismatch" { format(evidence, "Wiki consistency · ", rule, ": ", detail, "\n"); }
    }
    for line in split(primary_summary(summary), "<br>") {
        check("Level 1 endpoint", range_match(line, first, false), line);
        check("Level 20 endpoint", range_match(line, last, true), line);
    }
    check("Direct quality percent", quality_percent(live, profiling::visible_quality(gem_value(live, "quality_type1_stat_text"))), gem_value(live, "quality_type1_stat1_id"));
    let duration = duration_issue(live, profiling::visible_quality(gem_value(live, "quality_type1_stat_text")), summary);
    if duration.len > 0 { check("Zero quality duration vs ordinary duration and level 1 ms", "Mismatch", duration); }
    if hold.len > 0 { format(c.holds, title, "\t", rev, "\t", key, "\t", hold, "\n"); }
    var numeric = 0; var body = str(""); var changes = 0; var order = false;
    let equivalent = equivalent_static(live, fresh);
    fn cell(value: u8[:]) { body.append("<td>"); patch_report::escape(body, value); body.append("</td>"); }
    fn change(field: u8[:], before: u8[:], after: u8[:]) {
        if before == after { return; }
        if equivalent && starts_with(field, "static_stat") { order = true; return; }
        var kind = str(review_kind(field, before, after));
        if kind == "Description" || kind == "Quality" || kind == "Gemling" {
            let left = profiling::visible_quality(before); let right = profiling::visible_quality(after);
            let delta = text_delta(left, right);
            fn reason() -> const u8[:] {
                if hold.len > 0 { return "Preserve"; }
                let prev = old.values.get(field); let same = old.values.get("skill_id");
                if prev && same && same[..] == skill && left != right && profiling::visible_quality(prev[..]) == left { return "Prior client"; }
                if delta != "Numbers" { return ""; }
                if field == "stat_text" {
                    if half_step(live, "level20_stat_text", range_end(left, true), range_end(right, true)) { return if range_end(left, false) == range_end(right, false) { "Level 20 half-step" } else { "Level 20 half-step; review start" }; }
                    let tier = gem_index(gem_value(fresh, "gem_tier"));
                    if tier > 1 && tier <= 20 && tier_explains(left, right, first, profiling::visible_quality(gem_value(fresh, str("level", tier, "_stat_text")))) { return "Level 1 vs tier"; }
                    if range_end(left, true) == range_end(right, true) { return "Lower bound only; review"; }
                }
                if half_step(live, field, left, right) { return "Exact half-step"; }
                return "Review";
            }
            let why = reason();
            if kind == "Description" && delta != "Presentation" {
                effect_changes(left, right) { label, a, b, from_section, to_section =>
                    let group = c.groups.get(str(key, "\t", b));
                    format(c.effects, title, "\t", rev, "\t", field, "\t", label, "\t", hold, "\t", why, "\t");
                    if group { c.effects.append(group[..]); }
                    for part in [a, b, from_section, to_section] {
                        c.effects.push('\t');
                        for ch in part { c.effects.push(if ch == '\n' || ch == '\t' || ch == '\r' { ' ' } else { ch }); }
                    }
                    c.effects.push('\n');
                };
            }
            if field == "quality_type1_stat_text" && duration.len > 0 {
                enqueue("Conflict", field, before, after, str(duration, ": ordinary description and level 1 duration contradict zero seconds"));
            }
            if why == "Prior client" && field == "stat_text" && delta == "Numbers" {
                enqueue("Patch", field, before, after, "Visible text matches prior client; only numbers changed");
            }
            format(c.text, title, "\t", rev, "\t", key, "\t", field, "\t", kind, "\t", delta, "\t", hold, "\t", why, "\n");
            format(kind, " · ", delta);
            if why.len > 0 { format(kind, " · ", why); }
        }
        if field == "gem_effect_id" && before.len == 0 { kind = str("Identity"); }
        if kind == "Number" {
            let old_id = numbered_stat(live, field); let current = numbered_stat(fresh, field);
            if ends_with(field, "_value") && (old_id.len == 0 || old_id != current) { kind = str("Stat association"); }
            else {
                if hold.len == 0 { numeric++; }
                let prev = old.values.get(field);
                let same_skill = old.values.get("skill_id");
                var comparable = prev && same_skill && same_skill[..] == skill;
                if current.len > 0 {
                    let stat = old.values.get(str(field[..field.len - 6], "_id"));
                    if !stat || stat[..] != current { comparable = false; }
                }
                if comparable && prev && prev[..] == before { kind = str("Prior client"); }
                if field != "cast_time" {
                    var why = str(if comparable && prev && prev[..] == before { "Wiki matches previous client" } else if comparable && prev && prev[..] == after { "Both clients agree" } else { "Check current draft" });
                    if current.len > 0 { format(why, ": ", current); }
                    enqueue(queue_priority(hold, kind, false), field, before, after, why);
                }
                if hold.len > 0 { kind = str("Hold: ", hold); }
                format(c.numbers, title, "\t", rev, "\t", field, "\t", current, "\t", before, "\t", after, "\t", key, "\t", kind, "\t");
                if comparable && prev { c.numbers.append(prev[..]); }
                c.numbers.push('\n');
            }
        }
        changes++; c.changes++;
        format(c.fields, title, "\t", rev, "\t", key, "\t", kind, "\t", field, "\n");
        body.append("<tr>"); cell(kind); cell(field); cell(before); cell(after); body.append("</tr>");
    }
    for f in fresh { change(f.key, gem_value(live, f.key), f.value); }
    for f in live { if !(any(fresh) { it.key == f.key }) { change(f.key, f.value, ""); } }
    if order { c.reordered++; }
    status(if hold.len > 0 { hold } else if changes > 0 { "review" } else if order { "reordered" } else { "match" });
    if hold.len > 0 { format(c.html, "<details class=hold><summary>Preserve · ", hold, " · "); }
    else if numeric > 0 { c.html.append("<details class=number><summary>Numeric review · "); } else { c.html.append("<details><summary>"); } patch_report::escape(c.html, title);
    format(c.html, " · ", changes, " differences", if order { " · equivalent stat order change" } else { "" }, "</summary><p><a href='https://www.poe2wiki.net/index.php?oldid=", rev, "'>Wiki revision ", rev, "</a> · ");
    patch_report::escape(c.html, key); c.html.append("</p><pre>");
    patch_report::escape(c.html, evidence);
    item_grants(gem_value(live, "drop_text")) { name =>
        let evidence = if c.uniques.contains(name) { "Wiki grant; client unique name" } else { "Wiki grant" };
        format(c.grants, title, "\t", rev, "\t", skill, "\t", name, "\t", evidence, "\t", hold, "\n");
        format(c.html, evidence, ": "); patch_report::escape(c.html, name); c.html.push('\n');
    };
    inputs.routes.each_row(key) { row =>
        c.html.append("Acquisition evidence: "); patch_report::escape(c.html, inputs.route_rows[row]); c.html.push('\n');
    };
    // Source rows precede the monster overlay. Join through the commanded
    // effect, not the player skill that issued the command.
    var timing = str(""); var commands: const u8[:][>..] = [];
    var relevant: i32[>..] = []; inputs.collect_sources(key, skill, metadata, relevant);
    var last:     i32      = -1;
    for id in relevant {
        if id == last { continue; } last = id;
        let row = inputs.source_rows[id];
        let target = row.target; let kind = row.kind; let source_id = row.source_id; let via = row.via;
        if source_id == key && kind == "minion command" {
            commands.push(target);
            let cast = gem_value(live, "cast_time"); let result = actor_time(via, cast);
            if result == "Commanded effect" { format(timing, target, ": ", via, "; "); }
            format(c.actors, title, "\t", rev, "\t", skill, "\t", target, "\t", cast, "\t", via, "\t", result, "\t", hold, "\n");
            format(c.html, "Wiki cast time matches: ", result, "\n");
        }
        let commanded = kind == "monster use" && (any(commands) { it == target });
        if commanded || target == skill || source_id == key || via == metadata { patch_report::escape(c.html, row.line); c.html.push('\n'); }
    }
    let cast = gem_value(live, "cast_time"); let current_cast = gem_value(fresh, "cast_time");
    let previous_cast = old.values.get("cast_time"); let prior_skill = old.values.get("skill_id");
    let prior_match = previous_cast && previous_cast[..] == cast && prior_skill && prior_skill[..] == skill;
    if review_kind("cast_time", cast, current_cast) == "Number" {
        enqueue(queue_priority(hold, if prior_match { "Prior client" } else { "Number" }, timing.len > 0), "cast_time", cast, current_cast, if timing.len > 0 { timing[..] } else if prior_match { "Wiki matches previous client" } else { "Check primary cast time" });
    }
    c.html.append("</pre><table><tr><th>Review<th>Field<th>Wiki<th>Client draft</tr>"); c.html.append(body); c.html.append("</table></details>\n");
}

fn main() {
    let a = args(); if a.len < 6 { abort("catalogue PATCH NUMBERED_GEMS PREFIX PRIOR_GEMS_OR_DASH SNAPSHOT_JSON ..."); }
    var index = profiling::ItemDrafts {}; var c = Catalogue {}; var drafts = str(""); var routes = str(""); var sources = str("");
    if !read_file(a[2], drafts) || !index.index_items(drafts, "gem") || !read_file(str(a[2], ".routes.tsv"), routes) || !read_file(str(a[2], ".sources.tsv"), sources) { abort(a[2]); }
    var variants = RowIndex {}; var routes_index = RowIndex {}; var sources_index = RowIndex {};
    var inputs = CatalogueInputs { variants: variants, routes: routes_index, sources: sources_index }; inputs.index_inputs(index, routes, sources);
    var names = str("");
    var mapping = str("");
    let path_groups = str(a[2], ".groups.tsv");
    if file_exists(path_groups) {
        if !read_file(path_groups, mapping) { abort(path_groups); }
        for row in split(mapping, '\n') {
            if row.len == 0 { continue; }
            let id, rest, ok = split_once(row, '\t'); let line, source, valid = split_once(rest, '\t');
            if !ok || !valid { abort(path_groups); }
            let lookup = row[..id.len + 1 + line.len];
            let existing = c.groups.get(lookup);
            if existing { if existing[..] != source { c.groups.insert(lookup, "Ambiguous"); } }
            else { c.groups.insert(lookup, source); }
        }
    }
    c.queue.append("priority\tarticle\trevision\tdraft\tevidence\tcurrent\tproposed\n");
    c.effects.append("article\trevision\tfield\tdifference\thold\tevidence\tclient_effect_row/stat_set: stats\twiki\tclient\twiki_section\tclient_section\n");
    c.cards.append("<!doctype html><meta charset=utf-8><title>Editorial queue</title><style>body{font:16px system-ui;margin:3%}td,th{padding:.5em;vertical-align:top;overflow-wrap:anywhere;text-align:left}th{position:sticky;top:0;background:#164253;color:white}table{width:100%;table-layout:fixed}tr:nth-child(even){background:#eff6fa}tr.Conflict,tr.Actor{background:#ffefd2}body:has(input:checked) .Patch{display:none}</style><h1>Editorial review · ");
    patch_report::escape(c.cards, a[1]);
    c.cards.append("</h1><p>Check the linked revision against the latest article before editing. Replace only the named value. Conflict: article contradicts itself. Actor: check whose timing belongs here. Review: verify the source. Patch: likely older client data. Protected articles excluded.</p><label><input type=checkbox checked> Hide likely patch updates</label><table><tr><th>Reason<th>Article<th>Evidence<th>Current field<th>Proposed field</tr>");
    if file_exists(str(a[2], ".uniques.txt")) {
        if !read_file(str(a[2], ".uniques.txt"), names) { abort("Missing unique stash names"); }
        for name in split(names, '\n') { if name.len > 0 { c.uniques.insert(name, true); } }
    }
    c.grants.append("article\trevision\tskill\titem\tevidence\thold\n");
    var prior = profiling::ItemDrafts {}; var previous = str("");
    if a[4] != "-" && (!read_file(a[4], previous) || !prior.index_items(previous, "gem")) { abort(a[4]); }
    c.seen.resize(index.ids.len, false);
    c.articles.append("article\trevision\tdraft\thold\n");
    c.prose.append(profiling::evidence_header());
    c.holds.append("article\trevision\tdraft\treason\n");
    c.internal.append("article\trevision\trule\tresult\thold\tevidence\n"); c.actors.append("article\trevision\tprimary\tcommanded\twiki_seconds\tclient_times\tmatch\thold\n");
    c.text.append("article\trevision\tdraft\tfield\tcategory\tdifference\thold\tevidence\n");
    c.numbers.append("article\trevision\tfield\tstat_id\twiki\tclient\tdraft\tcategory\tprevious\n");
    c.tables.append("article\trevision\trows\theader\n");
    c.log.append("article\trevision\tstatus\n"); c.fields.append("article\trevision\tdraft\tcategory\tfield\n");
    c.html.append("<!doctype html><meta charset=utf-8><title>Gem review</title><style>body{font:16px system-ui;margin:3%}details{border-bottom:1px solid #ccc;padding:.4em}summary{cursor:pointer;color:#064775}table{width:100%;table-layout:fixed}td,th{overflow-wrap:anywhere;vertical-align:top;padding:.4em;text-align:left}tr:nth-child(even){background:#eff6fa}.number summary{color:#9e3b18;font-weight:bold}body:has(#num:checked) details:not(.number),body:has(#hide:checked) .hold{display:none}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Gem comparison · ");
    patch_report::escape(c.html, a[1]); c.html.append("</h1><p>Prior client = wiki agrees with the supplied older draft. Differences are not verdicts. Preserve wiki-only text. Acquisition evidence does not establish live availability. A client unique name confirms the item name, not the wiki grant. Source rows show skill, relation, source and link.</p><label><input id=num type=checkbox> Show only pages with numeric review (excludes holds)</label> <label><input id=hide type=checkbox> Hide protected articles</label>");
    for path in a[5..] {
        var raw = str(""); if !read_file(path, raw) { abort(path); }
        let valid = profiling::wiki_snapshot(raw) { title, revision, content => c.compare_page(index, prior, title, revision, content, a[1], inputs); };
        if !valid { abort(path); }
    }
    var unmatched = str(""); for id, i in index.ids { if !c.seen[i] { format(unmatched, id, "\n"); } }
    fn save(ext: u8[:], data: u8[:]) { if !write_file(str(a[3], ext), data) { abort(ext); } }
    c.cards.append("</table>"); save(".queue.html", c.cards); save(".queue.tsv", c.queue); save(".effects.tsv", c.effects);
    save(".internal.tsv", c.internal); save(".actors.tsv", c.actors);
    save(".grants.tsv", c.grants);
    save(".articles.tsv", c.articles);
    save(".prose.tsv", c.prose);
    save(".holds.tsv", c.holds); save(".descriptions.tsv", c.text);
    save(".numbers.tsv", c.numbers); save(".tables.tsv", c.tables);
    save(".html", c.html); save(".pages.tsv", c.log); save(".fields.tsv", c.fields); save(".unmatched.txt", unmatched);
    print("titles ", c.total, " compared ", c.compared, " differences ", c.changes, " reordered ", c.reordered);
}
