// The wiki consumes numbered arguments, not the audit's compact tables.
import std;
import game from "../game";

fn wiki_item(fields: GemField[:]) -> u8[>..] {
    var out = str("{{Item\n");
    for f in fields {
        format(out, "|", f.key);
        for i in f.key.len..40 { out.push(' '); }
        out.append("= ");
        game::wiki_argument(out, f.value);
        out.push('\n');
    }
    out.append("}}");
    return out;
}

fn wiki_gem(page: SkillPage&) -> u8[>..] {
    var sorted: GemOrderedField[>..] = [];
    for f in page.fields {
        if gem_table_field(f.key) || f.key == "gem_format" || f.key == "gem_level_count" || f.key == "gem_fixed_level" { continue; }
        sorted.push(GemOrderedField { f, gem_field_order(f.key) });
    }
    sort(sorted) { a, b => gem_order_less(a.order, b.order) };
    var fields:  GemField[>..] = [];
    var bytes:   u8[>..]       = [];
    var summary: u8[>..]       = [];
    var heading = -1;
    let multi = gem_value(page.fields, "skill_section2_text").len > 0;
    for entry, i in sorted {
        let f = entry.field;
        if entry.order.index != 100 { fields.push(f); continue; }
        if ends_with(f.key, "_name") { heading = i; }
        if !ends_with(f.key, "_text") { continue; }
        let label = if heading >= 0 { sorted[heading].field.value }
            else if multi && summary.len == 0 { gem_value(page.fields, "active_skill_name") } else { "" };
        if summary.len > 0 { summary.append("<br><br>"); }
        if label.len > 0 { format(summary, "<big>{{c|gem|", label, "}}</big><br>"); }
        format_replaced(summary, f.value, "\n", "<br>");
        heading = -1;
    }
    if summary.len > 0 { gem_field_add(fields, bytes, "stat_text", summary); }
    // Module:Skill derives the count and fails if max_level is supplied.
    let p .= page.progression;
    // Stable grouping keeps each level's costs, text and stat pairs together.
    var rows: GemRow[>..] = [];
    rows.append(p.rows);
    stable_sort(rows) { a, b =>
        let x = if a.table == "gem_quality_stats" { -1 } else { a.group };
        let y = if b.table == "gem_quality_stats" { -1 } else { b.group };
        x < y || (x == y && a.slot < b.slot)
    };
    var at = 0;
    for i in p.count + 1 {
        let level = if i > 0 && p.fixed > 0 { p.fixed } else { i };
        let prefix = if i == 0 { str("static") } else { str("level", i) };
        if i > 0 { cell_field(fields, bytes, prefix, str(level)); }
        while at < rows.len && (rows[at].table == "gem_quality_stats" || rows[at].group == level) {
            let row = rows[at]; at++;
            if row.slot > 0 {
                let label = if row.table == "gem_quality_stats" { str("quality_type", row.group, "_stat", row.slot) } else { str(prefix, "_stat", row.slot) };
                cell_field(fields, bytes, str(label, "_id"), row.key);
                cell_field(fields, bytes, str(label, "_value"), row.value);
            } else {
                let key = if row.table == "gem_level_text" { "stat_text" } else { row.key };
                cell_field(fields, bytes, str(prefix, "_", key), row.value);
            }
        }
    }
    return wiki_item(fields);
}
