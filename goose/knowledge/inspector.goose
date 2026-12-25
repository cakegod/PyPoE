namespace knowledge;
import game from "../game";
import profiling from "../profiling";
import json;
import os;
import std;

fn endpoint(v: View&, out: u8[>..]&, node: i32) {
    let table = v.g.owner(node); let spec = v.specs[table];
    format(out, "{\"kind\":", quoted(kind_of(spec.name)), ",\"table\":", quoted(spec.name), ",\"row\":", node - v.g.bases[table],
           ",\"id\":", quoted(v.ids.identity(node)), ",\"path\":", quoted(v.inputs[table].path), ",\"sha256\":", quoted(v.inputs[table].object), "}");
}
fn neighbours(v: View&, out: u8[>..]&, node: i32, incoming: bool, offset: i64, limit: i64) {
    var total = 0; out.append("{\"edges\":[");
    v.g.each(node, incoming) { e =>
        let i = total; total++;
        if i >= offset && i - offset < limit {
            if i > offset { out.push(','); }
            let rel = v.g.relations[e.rel]; let fields = words(v.specs[rel.source].description);
            let field, encoding, ok = split_once(fields[rel.column], ':');
            format(out, "{\"column\":", rel.column, ",\"field\":", quoted(field), ",\"encoding\":", quoted(encoding), ",\"element\":", e.element, ",\"peer\":");
            v.endpoint(out, if incoming { e.src } else { e.dst }); out.push('}');
        }
    };
    format(out, "],\"offset\":", offset, ",\"total\":", total, "}");
}
fn document(v: View&, h: Header, token: u8[:], offset: i64) -> u8[>..] {
    let node = v.entity(token); let owner = v.g.owner(node); let row = node - v.g.bases[owner];
    var out = str("{\"version\":1,\"generation\":", quoted(h.generation), ",\"game\":", h.game_id, ",\"build\":", quoted(h.patch),
        ",\"schema\":", quoted(h.schema), ",\"opened\":", h.opened, ",\"catalogued\":", v.specs.len, ",\"entity\":");
    v.endpoint(out, node); out.append(",\"fields\":[");
    v.with_table(owner) { t =>
        for c, i in t.columns {
            if i > 0 { out.push(','); }
            // Preserve integer precision and special values even in JS consumers.
            let value = cell_json(t, row, c);
            format(out, "{\"column\":", i, ",\"name\":", quoted(c.name), ",\"encoding\":", quoted(c.encoding),
                ",\"offset\":", c.offset, ",\"width\":", c.size, ",\"raw\":", quoted(value), "}");
        }
        out.append("],\"statRanges\":["); v.stat_evidence(out, node, t, h.game_id == 1);
    };
    out.append("],\"outgoing\":"); v.neighbours(out, node, false, offset, 200);
    out.append(",\"incoming\":"); v.neighbours(out, node, true, offset, 200);
    out.push('}'); return out;
}
fn html(data: u8[:]) -> u8[>..] {
    let page = embed_file("inspector.html"); let marker = "<!--entity-->"; let at = find(page, marker);
    var out = str(page[..at]); format_replaced(out, data, "<", "\\u003c"); out.append(page[at + marker.len..]); return out;
}
fn inspect_page(root: u8[:], id: u8[:], token: u8[:], offset: i64, web: bool) -> u8[>..] {
    var result = str("");
    with_generation(root, id, true) { v, h =>
        let data = v.document(h, token, offset);
        if web { result.append(html(data)); } else { result.append(data); }
    };
    return result;
}

// Only qualify checked stat links. An inactive numeric slot, even a nonzero
// one, is not evidence that the modifier grants a stat.
fn ranges(v: View&, out: u8[>..]&, node: i32, table: game::Table&, first: bool, via: i32, element: i32) {
    let owner = v.g.owner(node); let row = node - v.g.bases[owner];
    let passive = v.specs[owner].name == "PassiveSkills.dat";
    let slots = game::stat_slots(table, first);
    fn add(e: profiling::Edge, slot: i64, low: game::Column, high: game::Column) {
        if low.encoding != "int" || high.encoding != "int" { return; }
        let a = table.cells(row, low); let b = table.cells(row, high);
        if a.missing(0) || b.missing(0) { return; }
        if out[out.len - 1] == '}' { out.push(','); }
        out.append("{\"source\":"); v.endpoint(out, node); out.append(",\"stat\":"); v.endpoint(out, e.dst);
        format(out, ",\"slot\":", slot, ",\"column\":", v.g.relations[e.rel].column, ",\"element\":", e.element,
            ",\"lowField\":", quoted(low.name), ",\"highField\":", quoted(high.name), ",\"minimum\":", a.integer(0), ",\"maximum\":", b.integer(0));
        if via >= 0 { format(out, ",\"implicitColumn\":", via, ",\"implicitElement\":", element); }
        out.push('}');
    }
    v.g.each(node, false) { e =>
        let rel = v.g.relations[e.rel];
        if v.specs[rel.target].name == "Stats.dat" {
            let link = table.columns[rel.column];
            if passive {
                if !first && link.name == "Stats" && e.element < 7 {
                    let c = table.column(str("Stat", e.element + 1, "Value")); add(e, e.element + 1, c, c);
                }
            } else {
                for slot in slots { if slot.link.offset == link.offset { add(e, slot.index, slot.low, slot.high); } }
            }
        }
    };
}
fn stat_evidence(v: View&, out: u8[>..]&, node: i32, table: game::Table&, first: bool) {
    let kind = v.specs[v.g.owner(node)].name;
    if kind == "Mods.dat" || kind == "PassiveSkills.dat" { v.ranges(out, node, table, first, -1, -1); }
    if kind != "BaseItemTypes.dat" { return; }
    var links: profiling::Edge[>..] = [];
    v.g.each(node, false) { e =>
        let r = v.g.relations[e.rel];
        if v.specs[r.target].name == "Mods.dat" && table.columns[r.column].name == (if first { "Implicit_ModsKeys" } else { "Implicit_Mods" }) { links.push(e); }
    };
    if links.len == 0 { return; }
    v.with_table(v.g.relations[links[0].rel].target) { mods =>
        for e in links { v.ranges(out, e.dst, mods, first, v.g.relations[e.rel].column, e.element); }
    };
}
