namespace profiling;
import game from "../game";
import std;

struct Change { offset: i64, kind: const u8[:], matched: i64, same: i64, compared: i64 }

// Require readable payloads throughout, not only on rows retained across builds.
fn plausible(t: game::Table&, c: game::Column) -> bool {
    for row in t.count {
        if !t.valid(row, c) { return false; }
        if !c.many && c.kind == game::Kind.Flag {
            let flag = t.cells(row, c);
            if flag.integer(0) > 1 { return false; }
        }
        if c.encoding == "ref|out" {
            let cell = t.cells(row, c);
            let high = game::pointer(cell.data, t.word, t.word);
            if high != 0 && !cell.missing(0) { return false; }
        }
    }
    return true;
}

// Never score a foreign ordinal or a payload pointer as a stable value.
fn evidence(old: game::Table&, now: game::Table&, at: i64, kind: u8[:]) -> Change {
    var result = Change { at, kind, 0, 0, 0 };
    var mapping: i32[>..] = [];
    if !align(old, now, mapping).valid { return result; }
    for hit, row in mapping {
        if hit < 0 { continue; }
        result.matched++;
        for c in old.columns {
            if c.many || c.kind == game::Kind.Ref { continue; }
            let d = now.column(c.name);
            if d.size == 0 { continue; }
            result.compared++;
            if c.kind == game::Kind.Text {
                let a, valid = old.text(row, c);
                let b, ok = now.text(hit, d);
                if valid && ok && a == b { result.same++; }
            } else if old.cells(row, c).data == now.cells(hit, d).data { result.same++; }
        }
    }
    return result;
}

// Enumerate a single contiguous field edit. The current schema is deliberately
// unavailable: the marker proposes a stride, not the location or interpretation.
fn evolve<F>(old: game::Table&, data: u8[:]) {
    let rows, width = shape(data);
    let delta = width - old.width;
    if old.width <= 0 || rows <= 0 || width <= 0 || delta == 0 { return; }
    for kind in ["remove", "bool", "int", "ref|string", "ref|out", "ref|list|int", "bool+ref|string", "two_lists"] {
        if (delta < 0) != (kind == "remove") { continue; }
        let desc: u8[>..] = if kind == "remove" { "" }
            else if kind == "bool+ref|string" { "_:bool __:ref|string" }
            else if kind == "two_lists" { "_:ref|list|ref|out __:ref|list|ref|out" }
            else { str("_:", kind) };
        let extra = game::layout(desc, old.word);
        if delta > 0 && extra[extra.len - 1].offset + extra[extra.len - 1].size != delta { continue; }
        for i in old.columns.len + 1 {
            let at = if i == old.columns.len { old.width } else { old.columns[i].offset };
            var fields: game::Column[>..] = [];
            fields.append(old.columns[..i]);
            for item in extra { var c = item; c.offset += at; fields.push(c); }
            var j = i;
            if delta < 0 {
                while j < old.columns.len && old.columns[j].offset < at - delta { j++; }
                if (if j == old.columns.len { old.width } else { old.columns[j].offset }) != at - delta { continue; }
            }
            for item in old.columns[j..] { var c = item; c.offset += delta; fields.push(c); }
            let now = game::open_dat(data, fields, old.word);
            if now.width != width { continue; }
            let bad = any(fields) { !plausible(now, it) };
            if bad { continue; }
            F(evidence(old, now, at, kind));
        }
    }
}
