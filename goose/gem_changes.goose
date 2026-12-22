import std;
import json;
import dictionary;

// Prior findings can contain nested evidence. Respect array order while
// ignoring the order of object members in a user-supplied baseline.
recursive fn same_json(a: json::Node&, b: json::Node&, depth: i64 = 0) -> bool {
    if depth > 64 { fail("Invalid gem audit baseline: finding nested too deeply"); return false; }
    match a.val {
        Null => { return match b.val { Null => true, _ => false }; },
        Bool v => { let x, ok = json::as_bool(b); return ok && x == v.v; },
        Int v => { let x, ok = json::as_i64(b); return ok && x == v.v; },
        Num v => { let x, ok = json::as_f64(b); return ok && x == v.v; },
        Str v => { let x, ok = json::as_string(b); return ok && x == v.s; },
        Arr v => {
            if !json_array(b) { return false; }
            var other = b.first;
            json::each(a) { entry =>
                if !other || !same_json(entry, other, depth + 1) { return false; }
                other .= other.next;
            };
            return !other;
        },
        Obj v => {
            if !(match b.val { Obj x => x.count == v.count, _ => false }) { return false; }
            json::each(a) { entry =>
                let other = json::member(b, entry.key);
                if !other || !same_json(entry, other, depth + 1) { return false; }
            };
            return true;
        },
    }
}

recursive fn previous_json(out: u8[>..]&, node: json::Node&, depth: i64 = 4) {
    if depth > 68 { fail("Invalid gem audit baseline: finding nested too deeply"); return; }
    let obj = json_object(node);
    if obj || json_array(node) {
        out.push(if obj { '{' } else { '[' });
        var first = true;
        json::each(node) { entry =>
            if !first { out.push(','); }
            first = false;
            out.push('\n');
            out.push_n(' ', (depth + 1) * 2);
            if obj { json::format_key(out, entry.key); out.push(' '); }
            previous_json(out, entry, depth + 1);
        };
        if !first { out.push('\n'); out.push_n(' ', depth * 2); }
        out.push(if obj { '}' } else { ']' });
        return;
    }
    match node.val {
        Null => { out.append("null"); },
        Bool v => { json::format_bool(out, v.v); },
        Int v => { json::format_int(out, v.v); },
        Num v => { json::format_number(out, v.v); },
        Str v => { json::format_string(out, v.s); },
        _ => {},
    }
}

fn evidence_changed(before: json::Node&, now: GemRecord&) -> bool {
    if field(before, "internal_reason") != now.internal { return true; }
    let stats = json::member(before, "untranslated_stats");
    if stats {
        if now.missing.len == 0 { return true; }
        var i = 0;
        json::each(stats) { stat =>
            let text, ok = json::as_string(stat);
            if !ok || i >= now.missing.len || text != now.missing[i] { return true; }
            i++;
        };
        if i != now.missing.len { return true; }
    } else if now.missing.len > 0 { return true; }
    let previous .= required_member(before, "findings");
    if now.checks.len == 0 { return previous.first != null; }
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let current, err = json::parse(now.findings, nodes, decoded);
    guard current else { fail(err); return true; }
    return !same_json(previous, current);
}

fn changed_cells(out: u8[>..]&, old: json::Node&, current: GemField[:]) {
    // Identical reports usually have the same ordering. Compare in place
    // first so unchanged skills need no per-cell allocations.
    var equal = true;
    var n = 0;
    json::each(old) { entry =>
        let value, ok = json::as_string(entry);
        if n >= current.len || entry.key != current[n].key || current[n].value != value { equal = false; }
        n++;
    };
    if equal && n == current.len { return; }
    var a: GemField[>..] = [];
    var b: GemField[>..] = [];
    json::each(old) { entry =>
        let value, ok = json::as_string(entry);
        a.push(GemField { entry.key, value });
    };
    b.append(current);
    sort(a) { x, y => compare(x.key, y.key) < 0 };
    sort(b) { x, y => compare(x.key, y.key) < 0 };
    var i = 0; var j = 0;
    while i < a.len || j < b.len {
        let cmp = if i == a.len { 1 } else if j == b.len { -1 } else { compare(a[i].key, b[j].key) };
        if cmp == 0 && a[i].value == b[j].value { i++; j++; continue; }
        if out.len > 0 { out.push(','); }
        out.append("\n          ");
        json::format_key(out, if cmp <= 0 { a[i].key } else { b[j].key });
        out.append(" {\n            \"before\": ");
        if cmp <= 0 { json::format_string(out, a[i].value); i++; } else { out.append("null"); }
        out.append(",\n            \"after\": ");
        if cmp >= 0 { json::format_string(out, b[j].value); j++; } else { out.append("null"); }
        out.append("\n          }");
    }
}

fn comparison_identity(out: u8[>..]&, id: u8[:], variant: u8[:], effect: u8[:], name: u8[:]) {
    if out.len > 0 { out.push(','); }
    out.append("\n      {\n        ");
    string_pair(out, "id", id);
    out.append(",\n        ");
    string_pair(out, "variant", variant, true);
    out.append(",\n        ");
    string_pair(out, "effect", effect, true);
    out.append(",\n        ");
    string_pair(out, "name", name);
}

fn comparison_rows(out: u8[>..]&, name: u8[:], rows: u8[:]) {
    out.append(",\n    ");
    json::format_key(out, name);
    out.append(" [");
    if rows.len > 0 { out.append(rows); out.append("\n    "); }
    out.push(']');
}

fn compare_gems(old: GemBaseline&, batch: GemBatch&, out: u8[>..]&, quiet: bool) -> bool {
    var failed = dictionary<const u8[:], bool> {};
    var unavailable: const u8[:][>..] = [];
    var added:       u8[>..]          = []; var removed: u8[>..] = []; var changed: u8[>..] = [];
    var additions = 0; var removals = 0; var edits = 0;
    for &row in batch.records {
        if row.status == "error" {
            if !failed.contains(row.metadata) { failed.insert(row.metadata, true); unavailable.push(row.metadata); }
            continue;
        }
        let match_id = old.index.get(str(row.metadata, "\x00", row.variant));
        if !match_id {
            comparison_identity(added, row.metadata, row.variant, row.effect, row.name);
            added.append("\n      }");
            additions++;
            continue;
        }
        let entry .= old.records[match_id];
        entry.matched = true;
        let before .= entry.row;
        var differences: u8[>..] = [];
        changed_cells(differences, required_member(before, "fields"), row.fields);
        if differences.len == 0 && !evidence_changed(before, row) { continue; }
        comparison_identity(changed, row.metadata, row.variant, row.effect, row.name);
        changed.append(",\n        \"fields\": {");
        if differences.len > 0 { changed.append(differences); changed.append("\n        "); }
        changed.append("},\n        \"previous_findings\": ");
        previous_json(changed, required_member(before, "findings"));
        changed.append(",\n        ");
        string_pair(changed, "previous_status", field(before, "status"));
        changed.append("\n      }");
        edits++;
    }
    for entry in old.records {
        let row .= entry.row;
        if entry.matched || failed.contains(field(row, "id")) { continue; }
        comparison_identity(removed, field(row, "id"), field(row, "variant"), field(row, "effect"), field(row, "name"));
        removed.append("\n      }");
        removals++;
    }
    out.append("{\n    ");
    string_pair(out, "build", old.build);
    out.append(",\n    ");
    string_pair(out, "bundle_index_sha256", old.digest);
    comparison_rows(out, "added", added);
    comparison_rows(out, "removed", removed);
    comparison_rows(out, "changed", changed);
    out.append(",\n    \"unavailable\": ");
    sort_names(unavailable);
    string_list(out, unavailable, "    ");
    out.append("\n  }");
    if !quiet { write_stderr(str("Since ", old.build, ": ", additions, " added, ", removals, " removed, ", edits, " changed.\n")); }
    return additions + removals + edits > 0;
}
