namespace profiling;
import game from "../game";
import dictionary;
import std;

// Only the native PoE 2 item export stream, not arbitrary wiki markup.
root struct ItemDrafts {
    ids: const u8[:][>..] = [],
    pages: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
}

fn index_items(d: ItemDrafts&, text: u8[:]) -> bool {
    var start = 0;
    while start < text.len {
        let tail = text[start..];
        if !starts_with(tail, "{{Item\n") { return false; }
        let next = find(tail, "\n\n{{Item\n");
        let end = if next >= 0 { next } else if ends_with(tail, "\n") { tail.len - 1 } else { tail.len };
        let page = tail[..end];
        if !ends_with(page, "\n}}") { return false; }
        let prefix, rest, present = split_once(page, "\n|metadata_id = ");
        if !present || find(rest, "\n|metadata_id = ") >= 0 { return false; }
        let id, suffix, complete = split_once(rest, '\n');
        if !complete || !starts_with(id, "Metadata/Items/") || !d.pages.insert(id, page) { return false; }
        d.ids.push(id);
        start += end + 2;
    }
    return d.ids.len > 0;
}

// The item renderer reads requirements by owner, against the DAT edge.
// Compare this component without promoting its key into the generic graph.
fn requirement_owners(old: game::Table&, now: game::Table&, base: Anchor&, owners: i32[>..]&) -> bool {
    let key = "BaseItemType";
    let fields = ["ReqStr", "ReqDex", "ReqInt"];
    for name in fields {
        if old.column(name).encoding != "int" || now.column(name).encoding != "int" { return false; }
    }
    var map: i32[>..] = [];
    if !align(old, now, map, key, base).valid { return false; }
    var retained: bool[>..] = []; retained.resize(now.count, false);
    let previous = old.column(key); let current = now.column(key);
    for hit, row in map {
        let source = old.cells(row, previous);
        let owner = base.map[source.integer(0)];
        if owner < 0 { continue; }
        if hit < 0 { owners.push(owner); continue; }
        retained[hit] = true;
        for name in fields {
            if compare_cell(old, row, old.column(name), now, hit, now.column(name), null) != Delta.Same {
                owners.push(owner); break;
            }
        }
    }
    for found, row in retained {
        if !found { let dest = now.cells(row, current); owners.push(dest.integer(0) as i32); }
    }
    return true;
}
