namespace game;
import binary;
import dictionary;
import std;

// Only requested graph IDs have entries. Positive row+1 is a row with an Id;
// negative -(row+1) is the fallback empty Id. Zero is a missing row.
struct PassiveRows { ready: bool = false, rows: dictionary<u16, i64> = dictionary<u16, i64> {} }

fn select_passive_rows(table: Table&, requested: u32[:], result: PassiveRows&) -> u8[] {
    result.ready = false;
    result.rows.clear();
    for key in requested {
        if key > 65535 { return str("PassiveSkillGraphId ", key, " out of range"); }
        result.rows.insert(key as u16, 0);
    }
    let graph = table.column("PassiveSkillGraphId");
    let identity = table.column("Id");
    if graph.encoding != "ushort" || graph.offset < 0 || graph.offset > table.width - 2 || identity.encoding != "ref|string" {
        return "Invalid PassiveSkills layout";
    }
    // The native DAT reader has already validated the row count and stride.
    // Unrelated rows only touch the fixed-width graph-ID column.
    var at = 4 + graph.offset;
    if result.rows.count > 0 {
        for row in table.count {
            let key = binary::u16le(table.data, at);
            at += table.width;
            let previous = result.rows.get(key);
            if !previous { continue; }
            let id, ok = table.text(row, identity);
            if !ok { return str("Invalid PassiveSkills Id at row ", row); }
            if previous == 0 || (previous < 0 && id.len > 0) {
                result.rows.insert(key, if id.len > 0 { row + 1 } else { -row - 1 });
            }
        }
    }
    result.ready = true;
    return "";
}

fn passive_row(result: PassiveRows&, key: u32) -> i64 {
    if !result.ready || key > 65535 { return -1; }
    let row = result.rows.get(key as u16);
    if !row { return -1; }
    return if row > 0 { row - 1 } else { -row - 1 };
}

fn passive_icon(path: u8[:]) -> u8[>..] {
    var folder: const u8[:] = path[..0]; var name: const u8[:] = path[..0];
    for part in split(path, '/') { folder = name; name = part; }
    let result = if ends_with(name, ".dds") { name[..name.len - 4] } else { name };
    if starts_with(path, "Art/2DArt/SkillIcons/passives/") && folder != "passives" { return str(result, " (", folder, ")"); }
    return str(result);
}

struct Branch { id: u32, first: i64 = -1, last: i64 = -1 }
struct Arc { target: u32, next: i64 = -1 }
root struct PassiveTree {
    rows: Branch[>..]          = [], arcs: Arc[>..] = [],
    ids:  dictionary<u32, i64> = dictionary<u32, i64> {},
}
fn node(t: PassiveTree&, id: u32) -> i64 {
    let row = t.ids.get(id);
    if row { return row; }
    t.ids.insert(id, t.rows.len);
    t.rows.push(Branch { id });
    return t.rows.len - 1;
}
fn connect(t: PassiveTree&, index: i64, id: u32, unique: bool = true) {
    if unique {
        var i = t.rows[index].first;
        while i >= 0 {
            if t.arcs[i].target == id { return; }
            i = t.arcs[i].next;
        }
    }
    let last = t.rows[index].last;
    if last < 0 { t.rows[index].first = t.arcs.len; } else { t.arcs[last].next = t.arcs.len; }
    t.rows[index].last = t.arcs.len;
    t.arcs.push(Arc { id });
}
// Append implicit reverse edges in node order, after all explicit links.
fn complete(t: PassiveTree&) {
    for row in t.rows {
        var i = row.first;
        while i >= 0 {
            let dest = t.ids.get(t.arcs[i].target);
            if dest { t.connect(dest, row.id); }
            i = t.arcs[i].next;
        }
    }
}
fn connections(t: PassiveTree&, id: u32) -> u32[>..] {
    var result: u32[>..] = [];
    let row = t.ids.get(id);
    if row {
        var i = t.rows[row].first;
        while i >= 0 {
            let arc = t.arcs[i];
            if t.ids.contains(arc.target) { result.push(arc.target); }
            i = arc.next;
        }
    }
    return result;
}
