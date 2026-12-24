namespace profiling;
import std;

// Stat set selectors are local to the granted effect, not DAT row IDs.
fn quality_target(index: i64, primary: i64, extra: i64[:]) -> i64 {
    if index == 0 { return primary; }
    if index < 0 || index > extra.len { return -1; }
    return extra[index - 1];
}

fn quality_title(cell: u8[:]) -> const u8[:] {
    if !starts_with(cell, "{{sl|") || !ends_with(cell, "}}") { return cell; }
    let name, alias, found = split_once(cell[5..cell.len-2], '|');
    return name;
}

fn visible_quality(raw: u8[:]) -> u8[>..] {
    var text = str("");
    for part, i in split(trim(raw), "[[") {
        if i == 0 { text.append(part); continue; }
        let link, tail, closed = split_once(part, "]]");
        if !closed { format(text, "[[", part); continue; }
        let title, label, alias = split_once(link, '|');
        format(text, if alias { label } else { title }, tail);
    }
    to_lower(text);
    var a = str(""); var b = str(""); var out = str("");
    format_replaced(a, text, "—", "-"); format_replaced(b, a, "–", "-");
    format_replaced(out, b, "<br />", "<br>");
    return out;
}

struct QualityRow { name: const u8[:], text: const u8[:], skill: const u8[:] = "" }

fn matches_skill(prior: QualityRow, row: QualityRow) -> bool {
    if starts_with(prior.name, "id=") { return row.skill.len > 0 && prior.name[3..] == row.skill; }
    return prior.name == row.name;
}

// Read only the effects table, never the version history. Preserve editorial
// link targets (e.g. Load Ice Shards) when matching by gem display name.
fn quality_table(rows: QualityRow[>..]&, article: u8[:], table: u8[>..]&, diff: u8[>..]&) -> bool {
    let intro, section, found = split_once(article, "! Skill !! Quality effect");
    let body, history, closed = split_once(section, "\n|}");
    if !found || !closed { return false; }
    var old: QualityRow[>..] = []; var cells: const u8[:][>..] = [];
    for raw in split(body, '\n') {
        let line = trim(raw);
        if line.len == 0 || line == "|-" { continue; }
        if !starts_with(line, "| ") { return false; }
        let cell, effect, ok = split_once(line[2..], " || ");
        if !ok || effect.len == 0 { return false; }
        let title, alias, named = split_once(cell, "|name=");
        if named && !ends_with(alias, "}}") { return false; }
        let name = if named { alias[..alias.len-2] } else if cell == "Companion: <Name><br>''(Tamed Beast)''" { "Companion" } else { quality_title(cell) };
        if (any(old) { it.name == name }) { return false; }
        old.push(QualityRow { name, effect }); cells.push(cell);
    }
    if old.len == 0 || rows.len == 0 { return false; }
    table.append("{| class=\"wikitable sortable expandable responsive-table\"\n! Skill !! Quality effect\n");
    diff.append("status\tskill\twiki\tclient\n");
    sort(rows) { a, b => compare(a.name, b.name) < 0 };
    for row, i in rows {
        if i > 0 && rows[i-1].name == row.name {
            if rows[i-1].text != row.text { return false; }
            continue;
        }
        var index = -1;
        for prior, j in old { if matches_skill(prior, row) { index = j; break; } }
        table.append("|-\n| ");
        if index < 0 {
            format(table, "{{sl|", row.name, "}}");
            format(diff, "client_only\t", row.name, "\t\t", row.text, "\n");
        } else {
            table.append(cells[index]);
            let before = old[index].text;
            let equal = visible_quality(before) == visible_quality(row.text);
            format(diff, if equal { "match" } else { "review" }, "\t", row.name, "\t", before, "\t", row.text, "\n");
        }
        format(table, " || ", row.text, "\n");
    }
    for prior in old {
        if !(any(rows) { matches_skill(prior, it) }) { format(diff, "wiki_only\t", prior.name, "\t", prior.text, "\t\n"); }
    }
    table.append("|}\n"); return true;
}
