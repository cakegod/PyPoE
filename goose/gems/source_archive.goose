import std;
import json;
import math;
import game from "../game";

// Inspect follows only the source relation whitelist. The row still carries
// every physical field, including raw keys that the archive never follows.
fn archive_cell(out: u8[>..]&, table: game::Table&, values: game::Cells&, pos: i64) -> bool {
    if values.kind == game::Kind.Text {
        let text, ok = table.string_at(values.integer(pos));
        if !ok { return false; }
        json::format_string(out, text);
    } else if values.missing(pos) { out.append("null"); }
    else if values.kind == game::Kind.Flag { json::format_bool(out, values.integer(pos) != 0); }
    else if values.kind == game::Kind.Ref { format(out, values.integer(pos) as! u64); }
    else if values.kind == game::Kind.Float {
        let n, ok = values.number(pos);
        if !ok || !is_finite(n) { return false; }
        json::format_number(out, n);
    } else { format(out, values.integer(pos)); }
    return true;
}

fn archive_field(out: u8[>..]&, table: game::Table&, row: i64, col: game::Column) -> bool {
    let cells, ok = table.values(row, col);
    if !ok { return false; }
    if !col.many { return archive_cell(out, table, cells, 0); }
    out.push('[');
    for i in cells.count {
        if i > 0 { out.push(','); }
        if !archive_cell(out, table, cells, i) { return false; }
    }
    out.push(']');
    return true;
}

fn archive_ref(out: u8[>..]&, name: u8[:], table: game::Table&, row: i64) -> bool {
    out.push('{');
    for key in ["Id", "Text"] {
        let col = table.column(key);
        if col.many || col.kind != game::Kind.Text { continue; }
        json::format_key(out, key);
        if !archive_field(out, table, row, col) { return false; }
        out.push(',');
    }
    format(out, "\"row\":", row, ",\"table\":");
    json::format_string(out, name);
    out.push('}');
    return true;
}

// Source-only primitive for an already selected uncut item. Do not substitute
// it for a SkillGems traversal, or hash this compact internal representation.
fn uncut_source(d: GemData&, row: i64, err: u8[>..]&) -> u8[>..] {
    let base = gem_table(d, "BaseItemTypes");
    let classes = gem_table(d, "ItemClasses");
    let skills = gem_table(d, "SkillGems");
    let kind = gem_ref(base, row, "ItemClass");
    if kind < 0 || !uncut_gem_class(gem_text(classes, kind, "Id")) {
        err.append("Expected an uncut gem with a resolved item class."); return str("");
    }
    let owner = skills.column("BaseItemType");
    if skills.width == 0 || owner.kind != game::Kind.Ref || owner.many {
        err.append("Expected a readable SkillGems table."); return str("");
    }
    for i in skills.count {
        let key = skills.cells(i, owner);
        if !key.missing(0) && key.integer(0) == row {
            err.append("An uncut gem with SkillGems rows needs the full source walker."); return str("");
        }
    }
    var item: u8[>..] = [];
    if !archive_ref(item, "BaseItemTypes.dat64", base, row) {
        err.append("Invalid BaseItemTypes reference."); return str("");
    }
    var out = str("{\"commands\":[],\"diagnostics\":[],\"item\":", item, ",\"tables\":{\"BaseItemTypes.dat64\":[{\"fields\":{");
    for col, i in base.columns {
        if i > 0 { out.push(','); }
        json::format_key(out, col.name);
        if !archive_field(out, base, row, col) {
            format(err, "Invalid BaseItemTypes field ", col.name, " at row ", row, "."); return str("");
        }
    }
    format(out, "},\"ref\":", item, ",\"resolved\":{\"ItemClass\":");
    if !archive_ref(out, "ItemClasses.dat64", classes, kind) {
        err.append("Invalid ItemClasses reference."); return str("");
    }
    out.append("}}]},\"variants\":[]}");
    return out;
}
