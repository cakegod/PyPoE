namespace patch_report;
import std;
import json;

// Dynamic values are always text, never raw markup or attribute values.
let HTML_SPECIAL = byte_set("&<>");
fn escape(out: u8[>..]&, text: u8[:]) {
    var i = 0;
    while i < text.len {
        let c = text[i];
        if c == '&' { out.append("&amp;"); }
        else if c == '<' { out.append("&lt;"); }
        else if c == '>' { out.append("&gt;"); }
        else {
            let next = find_any(text[i..], HTML_SPECIAL);
            if next < 0 { out.append(text[i..]); return; }
            out.append(text[i..i + next]); i += next; continue;
        }
        i++;
    }
}

fn value(out: u8[>..]&, raw: u8[:], title: bool = false) -> bool {
    if raw == "null" { out.append("<i>Absent</i>"); return true; }
    var nodes: json::Node[>..] = []; var decoded: u8[>..] = [];
    let root, err = json::parse(raw, nodes, decoded);
    guard root else { return false; }
    let s, ok = json::as_string(root);
    if !ok { return false; }
    if title {
        for line in split(s, '\n') {
            let key, name, found = split_once(line, '=');
            if found && trim(key) == "|name" && trim(name).len > 0 {
                out.append("<strong>"); escape(out, trim(name)); out.append("</strong> "); break;
            }
        }
    } else if s.len == 0 { out.append("<i>Empty</i>"); }
    else { escape(out, s); }
    return true;
}

fn pair(out: u8[>..]&, a: u8[:], b: u8[:]) -> bool {
    out.append("<div class=pair><pre><b>Before</b>");
    if !value(out, a) { return false; }
    out.append("</pre><pre><b>After</b>");
    if !value(out, b) { return false; }
    out.append("</pre></div>");
    return true;
}

fn source(out: u8[>..]&, fields: const u8[:][:]) {
    escape(out, fields[0]); out.push('.'); escape(out, fields[1]);
    out.append(" · rows "); escape(out, fields[2]); out.append(" → "); escape(out, fields[3]);
    out.append(" · "); escape(out, fields[4]); out.append(" → "); escape(out, fields[5]);
}

// The comparator emits fields and their inputs before the owning draft.
// Buffer only that draft's lines; an input can precede or follow its field.
fn draft(out: u8[>..]&, f: const u8[:][:], lines: const u8[:][:]) -> bool {
    let edit = f[1] == "edited";
    if !edit && lines.len != 0 { return false; }
    out.append("<details class=card><summary><span>"); escape(out, f[1]); out.append("</span> ");
    if f[2] == "missed" { out.append("<mark>Missed</mark> "); }
    if !value(out, if f[1] == "removed" { f[4] } else { f[5] }, true) || !value(out, f[3]) { return false; }
    out.append("</summary>");
    var links = 0;
    for line in lines {
        let x = split(line, '\t');
        if x[1] != f[3] { return false; }
        if x[0] != "field" { continue; }
        out.append("<article><h3>"); escape(out, x[2]); out.append("</h3>");
        if !pair(out, x[3], x[4]) { return false; }
        var known = x.len == 11;
        if known { out.append("<p>Direct · "); source(out, x[5..]); out.append("</p>"); }
        for other in lines {
            if starts_with(other, "field\t") { continue; }
            let y = split(other, '\t');
            if y[2] != x[2] { continue; }
            links++; known = true;
            if y[0] == "field_input" {
                out.append("<p>Supporting · "); escape(out, y[3]); out.append(" · "); source(out, y[4..]);
            } else {
                out.append("<p>Context · "); escape(out, y[3]);
                out.append(if y[3] == "PSG" { " · graph node " } else { " · Stats.dat row " }); escape(out, y[4]);
            }
            out.append("</p>");
        }
        if !known { out.append("<p class=unknown>No linked source</p>"); }
        out.append("</article>");
    }
    for line in lines { if !starts_with(line, "field\t") { links--; } }
    if links != 0 { return false; }
    if edit && lines.len > 0 { out.append("<details><summary>Full wiki drafts</summary>"); }
    if !pair(out, f[4], f[5]) { return false; }
    if edit && lines.len > 0 { out.append("</details>"); }
    out.append("</details>\n");
    return true;
}

fn section(out: u8[>..]&, topic: u8[:], text: u8[:]) -> bool {
    var pending:   const u8[:][>..] = [];
    var unchanged: u8[>..]          = [];
    var counts:    i64[5]           = [0, 0, 0, 0, 0];
    var done = false;
    out.append("<section><h2>"); escape(out, topic); out.append("</h2>");
    for line in split(text, '\n') {
        if line.len == 0 { continue; }
        if done { return false; }
        let f = split(line, '\t');
        if f[0] == "draft" {
            if f.len != 6 { return false; }
            if f[1] == "added" { counts[0]++; } else if f[1] == "edited" { counts[1]++; }
            else if f[1] == "removed" { counts[2]++; } else { return false; }
            if (f[1] == "added") != (f[4] == "null") || (f[1] == "removed") != (f[5] == "null") { return false; }
            if f[1] == "removed" { if f[2] != "-" { return false; } }
            else if f[2] == "missed" { counts[3]++; } else if f[2] != "predicted" { return false; }
            if !draft(out, f, pending) { return false; }
            pending.clear();
        } else if f[0] == "unchanged" {
            if f.len != 2 || pending.len != 0 { return false; }
            counts[4]++; unchanged.append("<li>");
            if !value(unchanged, f[1]) { return false; }
            unchanged.append("</li>");
        } else if f[0] == "render_summary" {
            if f.len != 17 || pending.len != 0 || f[1] != "old" || f[3] != "new" || f[15] != "not_rendered" { return false; }
            let old, ok = parse_int(f[2]); let now, valid = parse_int(f[4]);
            if !ok || !valid || old < counts[2] || now < counts[0] || old - counts[2] != now - counts[0] ||
               counts[1] + counts[4] > now - counts[0] { return false; }
            for k, i in ["added", "edited", "removed", "missed", "predicted_unchanged"] {
                let n, ok = parse_int(f[6 + i * 2]);
                if f[5 + i * 2] != k || !ok || counts[i] != n { return false; }
            }
            done = true;
        } else if (f[0] == "field" && (f.len == 11 || (f.len == 6 && f[5] == "unresolved"))) ||
                  (f[0] == "field_input" && f.len == 10) || (f[0] == "field_context" && f.len == 5) { pending.push(line); }
        else { return false; }
    }
    if !done { return false; }
    format(out, "<div class=totals>", counts[0], " added · ", counts[1], " edited · ", counts[2], " removed · ", counts[3], " missed</div>");
    if counts[4] > 0 {
        format(out, "<details class=unchanged><summary>", counts[4], " predicted but unchanged</summary><ul>");
        out.append(unchanged); out.append("</ul></details>");
    }
    out.append("</section>\n");
    return true;
}

// Keep TSV in escaped text, not executable JS. Only retain the gem-specific
// edits used by the trace, not every changed cell in the installation.
fn explorer(out: u8[>..]&, text: u8[:]) -> bool {
    out.append("<div hidden id=references>");
    var done = false;
    for line in split(text, '\n') {
        let kind, rest, ok = split_once(line, '\t');
        if kind == "diff_summary" { done = true; continue; }
        var size = 0;
        if kind == "review_link" { size = 7; }
        else if kind == "review_source" || kind == "review_item" { size = 5; }
        else if kind == "level_change" { size = 9; }
        else if kind == "change" && (starts_with(rest, "ActiveSkills.dat\t") || starts_with(rest, "GrantedEffectStatSets.dat\t")) { size = 9; }
        else { continue; }
        if done || split(line, '\t').len != size { return false; }
        escape(out, line); out.push('\n');
    }
    out.append("</div>");
    return done;
}

// Findings also cover unchanged drafts. Keep these out of the patch-change counts.
fn correctness(out: u8[>..]&, patch: u8[:], text: u8[:]) -> bool {
    var count = 0; var started = false; var done = false;
    out.append("<section><h2>Correctness checks</h2><p>Current patch, including unchanged drafts. These are leads, not confirmed errors. Check the in-game wording before editing. A missing input is tested as zero.</p>");
    for line in split(text, '\n') {
        if line.len == 0 { continue; }
        if done { return false; }
        let f = split(line, '\t'); let kind = f[0];
        if !started {
            if f.len != 2 || kind != "audit_build" || f[1] != patch { return false; }
            started = true; continue;
        }
        if kind == "audit_build" { return false; }
        if kind == "gem_stat_summary" || kind == "description_summary" {
            if kind == "gem_stat_summary" && f.len == 9 {
                out.append("<div class=totals>Gem stat matches by level: "); escape(out, f[2]); out.append(" · quality matches: "); escape(out, f[4]);
            } else if kind == "description_summary" && f.len == 5 {
                out.append("<div class=totals>Modifier slots with matching text: "); escape(out, f[4]); out.append(" of "); escape(out, f[2]);
                out.append(" examined. Suppressed, unsupported and absent rules are not counted as errors.");
            } else { return false; }
            out.append("</div>"); continue;
        }
        if kind == "audit_summary" {
            if f.len != 12 || f[6] != "matched" || f[8] != "disagreed" || f[10] != "no_source" { return false; }
            done = f[1] == "gem";
            out.append("<div class=totals>"); escape(out, f[1]); out.append(" · "); escape(out, f[7]);
            out.append(" numerical matches · "); escape(out, f[9]); out.append(" differences · "); escape(out, f[11]); out.append(" without source</div>");
            continue;
        }
        var title:    const u8[:] = "";
        var evidence: u8[>..]     = [];
        if kind == "partial_rule" || kind == "blank_rule" {
            if f.len != 9 && !(kind == "partial_rule" && f.len == 10) { return false; }
            if (f[4] == "0" && f[5] == "0") || (f[7] != "unmatched_conditions" && f[7] != "empty_template" && f[7] != "line_not_found" && f[7] != "matching_rule") { continue; }
            title = if kind == "blank_rule" { "Blank description" } else { "Check part of the description" };
            if f.len == 10 { evidence.append("Draft: "); format_replaced(evidence, f[9], "<br>", "\n"); evidence.append("\n\n"); }
            format(evidence, "Stat ", f[2], ": ", f[3], " = ", f[4], " to ", f[5], "\n", f[6], "\n");
            if f[7] == "unmatched_conditions" {
                evidence.append("No condition matched. Input and required ranges:");
                let rules = split(f[8], ';');
                for rule, i in rules {
                    if contains(rules[..i], rule) { continue; }
                    evidence.push('\n'); format_replaced(evidence, rule, "..9223372036854775807", " or more");
                }
            }
            else if f[7] == "empty_template" { evidence.append("The selected rule has no text."); }
            else { format(evidence, "A rule matched but its line was not found. ", f[8]); }
        } else if kind == "gem_stat_gap" {
            if f.len != 6 { return false; }
            title = if f[2] == "-1" { "Quality effect" } else { "Gem effect" };
            if f[2] != "-1" { format(evidence, "Level ", f[2], " · "); }
            format(evidence, f[3], " · expected ", f[4], " · ", f[5]);
        } else if kind == "gem_vector_gap" {
            if f.len != 6 { return false; }
            title = "Incomplete game data";
            format(evidence, f[3], " row ", f[2], ": ", f[4], " stat slots, ", f[5], " amounts. A slot may be empty.");
        } else if kind == "calculation_gap" {
            if f.len != 7 { return false; }
            title = "Gem calculation";
            format(evidence, "Level ", f[2], " · ", f[3], " · draft ", f[4], " · expected ", f[5], " (", f[6], ")");
        } else if kind == "no_source" || kind == "disagreement" || kind == "level_no_source" || kind == "level_disagreement" {
            if f.len < 9 { return false; }
            title = "Numerical check"; format(evidence, kind, " · ", f[2], " · ", f[3], " · draft ", f[4], " · ", f[5], " row ", f[6], " · ", f[7]);
        } else { continue; }
        count++;
        out.append("<details class=card><summary><span>review</span> "); escape(out, title); out.append(" · "); escape(out, f[1]);
        out.append("</summary><pre>"); escape(out, evidence); out.append("</pre></details>");
    }
    format(out, "<div class=totals>", count, " findings for review</div></section>");
    return done;
}

fn semantics(out: u8[>..]&, patch: u8[:], text: u8[:]) -> bool {
    var started = false; var done = false; var gaps = 0; var alternate = 0;
    var current: const u8[:] = text[..0];
    out.append("<section><h2>Gem descriptions</h2><p>Review = missing description or invalid stat set. Alternate = Advanced Thaumaturgy text appears under standard quality instead of being exclusive to the Gemling notable.</p>");
    for line in split(text, '\n') {
        if line.len == 0 { continue; }
        if done { return false; }
        let f = split(line, '\t');
        if !started {
            if f.len != 2 || f[0] != "semantic_build" || f[1] != patch { return false; }
            started = true; continue;
        }
        if current.len > 0 && (f[0] != "gem_alt_line" || f.len != 3 || current != f[1]) {
            out.append("</pre></details>"); current = text[..0];
        }
        if f[0] == "gem_alt_line" && f.len == 3 && f[1].len > 0 {
            if current.len == 0 {
                current = f[1]; alternate++;
                out.append("<details class=card><summary><span>alternate</span> "); escape(out, current);
                out.append("</summary><p>GrantedEffectQualityStats · AltStats → quality_type1_stat_text</p><pre>");
            }
            escape(out, f[2]); out.push('\n');
        } else if f[0] == "gem_line_gap" && f.len == 8 {
            gaps++;
            out.append("<details class=card><summary><span>review</span> "); escape(out, f[1]); out.append(" · "); escape(out, f[2]);
            out.append("</summary><p>Granted effect row "); escape(out, f[3]); out.append(" · stat set "); escape(out, f[4]);
            out.append(" · "); escape(out, f[5]); out.append(" · "); escape(out, f[6]); out.append(" calculation</p><pre>Expected: "); escape(out, f[7]); out.append("</pre></details>");
        } else if f[0] == "semantic_summary" && f.len == 19 {
            for key, i in ["drafts", "primary", "secondary", "quality", "integer", "missing", "alt_drafts", "skipped", "levels"] {
                let n, ok = parse_int(f[2 * i + 2]);
                if !ok || n < 0 || f[2 * i + 1] != key || (key == "missing" && n != gaps) || (key == "alt_drafts" && n != alternate) { return false; }
            }
            format(out, "<div class=totals>", gaps, " description or target gaps · ", alternate, " drafts with Gemling text in standard quality · ");
            escape(out, f[10]); out.append(" checks with independent arithmetic · "); escape(out, f[16]); out.append(" candidates skipped</div>");
            done = true;
        } else { return false; }
    }
    out.append("</section>"); return done;
}
