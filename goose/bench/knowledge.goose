import game from "../game";
import storage from "../storage";
import profiling from "../profiling";
import std;
import json;

fn kind_of(table: u8[:]) -> const u8[:] {
    if table == "BaseItemTypes.dat" { return "Item"; }
    if table == "ItemClasses.dat" { return "ItemClass"; }
    if table == "Mods.dat" { return "Modifier"; }
    if table == "Stats.dat" { return "Stat"; }
    if table == "PassiveSkills.dat" { return "Passive"; }
    if table == "GrantedEffects.dat" { return "Skill"; }
    if table == "GrantedEffectStatSets.dat" { return "StatSet"; }
    if table == "WorldAreas.dat" { return "Area"; }
    if table == "MonsterVarieties.dat" { return "Monster"; }
    if table == "MonsterPacks.dat" { return "Pack"; }
    if table == "BuffDefinitions.dat" { return "Buff"; }
    if table == "Quest.dat" { return "Quest"; }
    if table == "Tags.dat" { return "Tag"; }
    return table;
}

fn collect_ids(ids: profiling::Identities&, t: game::Table&) {
    let c = t.column("Id");
    for row in t.count {
        if !c.many && c.kind == game::Kind.Text {
            let key, ok = t.text(row, c);
            if ok { ids.record(key); continue; }
        } else if !c.many && (c.kind == game::Kind.Unsigned || c.kind == game::Kind.Signed) {
            let x = t.cells(row, c);
            if !x.missing(0) {
                if c.kind == game::Kind.Unsigned { ids.record(str(x.integer(0) as! u64)); }
                else { ids.record(str(x.integer(0))); }
                continue;
            }
        }
        ids.record("");
    }
}

fn quoted(text: u8[:]) -> u8[>..] { var out = str(""); json::format_string(out, text); return out; }

struct View {
    g: profiling::Graph&, ids: profiling::Identities&, specs: game::TableSpec[:], inputs: Input[:], root: const u8[:], index: storage::Index&,
}
fn entity(v: View&, token: u8[:]) -> i32 {
    let kind, key, ok = split_once(token, ':');
    if !ok || key.len == 0 { abort("expected KIND:ID or TABLE.dat:#ROW"); }
    for spec, i in v.specs {
        if kind != spec.name && kind != kind_of(spec.name) { continue; }
        let count = v.inputs[i].rows;
        if count < 0 { abort(v.inputs[i].status); }
        if key[0] == '#' {
            let n, valid = parse_int(key[1..]);
            if !valid || n < 0 || n >= count { abort("invalid row"); }
            return v.g.bases[i] + n as i32;
        }
        let node = v.ids.resolve(v.g.bases[i], count, key);
        if node == -2 { abort("ambiguous Id; select #ROW"); }
        if node < 0 { abort("Id not found; tables without Id require #ROW"); }
        return node as i32;
    }
    abort("unknown kind or table");
}
fn label(v: View&, node: i32) -> u8[>..] {
    let i = v.g.owner(node);
    let key = v.ids.identity(node);
    return str(kind_of(v.specs[i].name), "\t", node - v.g.bases[i], "\t", quoted(key));
}
fn with_table<F>(v: View&, i: i64) {
    let input = v.inputs[i]; var data: u8[>..] = [];
    if input.rows < 0 || !storage::load(v.root, input.path, v.index, data) { abort(v.specs[i].name); }
    let word = if ends_with(input.path, ".dat") { 4 } else { 8 };
    let fields = game::layout(v.specs[i].description, word);
    let t = game::open_dat(data, fields, word);
    if t.width == 0 || t.count != input.rows { abort(input.path); }
    F(t);
}
fn investigate_entity(v: View&, a: u8[:][:]) {
    let mode = a[5];
    let node = v.entity(a[6]); let table = v.g.owner(node); let row = node - v.g.bases[table];
    print("entity\t", v.label(node), "\t", v.inputs[table].path);
    if mode == "impact" {
        let hops, ok = parse_int(a[7]); if !ok || hops < 1 { abort("expected positive hop count"); }
        v.g.impact_many([node], hops) { hit, depth, via => print("impact\t", depth, "\t", v.label(hit as i32), "\t", v.label(via as i32)); };
        return;
    }
    var names: const u8[:][>..] = []; names.resize(v.g.relations.len, "");
    fn edge(e: profiling::Edge) {
        let r = v.g.relations[e.rel];
        if names[e.rel].len == 0 {
            let fields = words(v.specs[r.source].description);
            let name, encoding, ok = split_once(fields[r.column], ':'); names[e.rel] = name;
        }
        print("validated\t", v.label(e.src), "\t", v.inputs[r.source].path, "\t", r.column, "\t", names[e.rel], "\t", e.element, "\t", v.label(e.dst));
    }
    if mode == "path" {
        let goal = v.entity(a[7]); let path, found = v.g.witness(node, goal);
        print("path\t", if found { "found" } else { "not_reached" }, "\t", path.len);
        for id in path { edge(v.g.edges[id]); }
        return;
    }
    if mode == "sources" { v.g.each(node, true, edge); return; }
    v.with_table(table) { t =>
        var matched = false;
        for c, i in t.columns {
            if mode == "explain" && c.name != a[7] { continue; }
            matched = true;
            print("cell\t", v.label(node), "\t", v.inputs[table].path, "\t", i, "\t", c.name, "\t", c.encoding, "\t", cell_json(t, row, c));
        }
        if !matched { abort("unknown column"); }
    };
    v.g.each(node, false) { e =>
        let r = v.g.relations[e.rel];
        if mode == "explain" {
            let fields = words(v.specs[table].description);
            let name, encoding, ok = split_once(fields[r.column], ':'); if name == a[7] { edge(e); }
        } else { edge(e); }
    };
}
