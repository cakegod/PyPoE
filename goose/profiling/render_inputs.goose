namespace profiling;
import std;
import dictionary;
import game from "../game";

// Group signatures cover every locale. Only compare the parsed English inputs.
fn same_rules(a: game::Descriptions&, b: game::Descriptions&, id: u8[:]) -> bool {
    var i = a.head(id); var j = b.head(id);
    while i >= 0 && j >= 0 {
        let x = a.links[i]; let y = b.links[j];
        if x.source != y.source || (x.group < 0) != (y.group < 0) { return false; }
        if x.group >= 0 {
            let p = a.groups[x.group]; let q = b.groups[y.group];
            if !game::same_ids(p, q) || p.quality != q.quality || p.rules.len != q.rules.len { return false; }
            for r, k in p.rules {
                let s = q.rules[k];
                if r.template != s.template || r.modifiers != s.modifiers || r.quality != s.quality { return false; }
                for bound, n in r.bounds {
                    let other = s.bounds[n];
                    if bound.low != other.low || bound.high != other.high || bound.rank != other.rank { return false; }
                }
            }
        }
        i = x.next; j = y.next;
    }
    return i == j;
}

struct Branch { id: u32, first: i64 = -1, last: i64 = -1 }
struct Arc { target: u32, next: i64 = -1 }
root struct Tree {
    rows: Branch[>..]          = [], arcs: Arc[>..] = [],
    ids:  dictionary<u32, i64> = dictionary<u32, i64> {},
}
fn node(t: Tree&, id: u32) -> i64 {
    let row = t.ids.get(id);
    if row { return row; }
    t.ids.insert(id, t.rows.len);
    t.rows.push(Branch { id });
    return t.rows.len - 1;
}
fn connect(t: Tree&, index: i64, id: u32, unique: bool = true) {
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
fn complete(t: Tree&) {
    for row in t.rows {
        var i = row.first;
        while i >= 0 {
            let dest = t.ids.get(t.arcs[i].target);
            if dest { t.connect(dest, row.id); }
            i = t.arcs[i].next;
        }
    }
}
fn connections(t: Tree&, id: u32) -> u32[>..] {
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

// Translate owners before comparing levels. Added and removed levels matter
// even if no surviving level changed. Never compare raw foreign row numbers.
fn level_owners(old: game::Table&, now: game::Table&, anchor: Anchor, changed: bool[>..]&, sets: bool = false, edits: ComponentEdit[>..]? = null) -> bool {
    changed.resize(anchor.current, false);
    let owner = now.column(if sets { "StatSet" } else { "GrantedEffect" });
    let level = if sets { "GemLevel" } else { "Level" };
    var map: i32[>..] = [];
    if !pair_join(old, now, owner, now.column(level), anchor, null, map) { return false; }
    var matched: bool[>..] = []; matched.resize(now.count, false);
    let prior = old.column(owner.name);
    for hit, row in map {
        if hit >= 0 { matched[hit] = true; continue; }
        let cell = old.cells(row, prior); let effect = anchor.map[cell.integer(0)];
        if effect >= 0 { changed[effect] = true; }
    }
    for found, row in matched {
        if !found { let cell = now.cells(row, owner); changed[cell.integer(0)] = true; }
    }
    for c, i in now.columns {
        if c.kind == game::Kind.Ref || c.name == level || placeholder(c.name) { continue; }
        let before = old.column(c.name);
        if before.encoding != c.encoding { return false; }
        for hit, row in map {
            if hit < 0 { continue; }
            let delta = compare_cell(old, row, before, now, hit, c, null);
            if delta == Delta.Unknown { return false; }
            if delta == Delta.Changed {
                let cell = now.cells(hit, owner); changed[cell.integer(0)] = true;
                if edits { edits.push(ComponentEdit { cell.integer(0) as i32, row as i32, hit, i as i32 }); }
            }
        }
    }
    return true;
}

// A gem header reads the tag name, not the stats referenced by the tag.
// Check every shortest path: the BFS predecessor alone can hide a skill edit.
fn indirect_tag_only(g: Graph&, depth: i32[:], node: i64, tags: i64) -> bool {
    if depth[node] != 2 { return false; }
    var indirect = false; var other = false;
    g.each(node, false) { e =>
        let d = depth[e.dst];
        if d == 1 && g.relations[e.rel].target == tags { indirect = true; }
        else if d == 0 || d == 1 { other = true; }
    };
    return indirect && !other;
}

// Only publish results after both owner indexes and all four lists validate.
fn quality_edits(old: game::Table&, now: game::Table&, effects: Anchor&, stats: Anchor&, edits: ComponentEdit[>..]&) -> bool {
    var map: i32[>..] = [];
    let joined = align(old, now, map, "GrantedEffect", effects);
    if !joined.valid { return false; }
    let prior = old.column("GrantedEffect"); let current = now.column("GrantedEffect");
    var matched: bool[>..] = []; matched.resize(now.count, false);
    for row in now.count {
        let cell = now.cells(row, current);
        if cell.integer(0) < 0 || cell.integer(0) >= effects.current { return false; }
    }
    for hit, row in map {
        let cell = old.cells(row, prior);
        let owner = effects.map[cell.integer(0)];
        if owner < 0 { continue; }
        if hit < 0 { edits.push(ComponentEdit { owner, row as i32, -1, -1 }); continue; }
        matched[hit] = true;
        for c, i in now.columns {
            let refs = c.name == "Stats" || c.name == "AltStats";
            if !refs && c.name != "StatsValuesPermille" && c.name != "AltStatValuesPermille" { continue; }
            let before = old.column(c.name);
            let delta = if refs { compare_cell(old, row, before, now, hit, c, stats) } else { compare_cell(old, row, before, now, hit, c, null) };
            if delta == Delta.Unknown { return false; }
            if delta == Delta.Changed { edits.push(ComponentEdit { owner, row as i32, hit, i as i32 }); }
        }
    }
    for found, row in matched {
        if !found { let cell = now.cells(row, current); edits.push(ComponentEdit { cell.integer(0) as i32, -1, row as i32, -1 }); }
    }
    return true;
}

// Only for the four PoE 2 wiki exports, not for general graph impact.
fn non_render_column(table: u8[:], column: u8[:]) -> bool {
    return (table == "ActiveSkills.dat" && (column == "AiScript" || column == "AIFile")) ||
           (table == "ItemVisualIdentity.dat" && column == "InventorySoundEffect") ||
           (table == "Stats.dat" && column == "Category");
}
