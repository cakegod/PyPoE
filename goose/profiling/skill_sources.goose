namespace profiling;
import std;
import dictionary;

// A loose modifier may be disabled or monster-only. Never equate it with an item.
root struct SkillSources {
    mods: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    items: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    linked: dictionary<const u8[:], bool> = dictionary<const u8[:], bool> {},
    keys: u8[>..] = [],
    edges: u8[>..] = [], table: u8[>..] = [],
}

fn source_kind(g: SkillSources&, skill: u8[:]) -> const u8[:] {
    if g.items.contains(skill) { return "item implicit"; }
    if g.linked.contains(skill) { return "linked effect"; }
    if g.mods.contains(skill) { return "modifier only"; }
    return "unresolved";
}

fn read_sources(g: SkillSources&, mods: u8[:], items: u8[:]) -> bool {
    var m = ItemDrafts {}; var b = ItemDrafts {};
    if !m.index_items(mods, "mod") || !b.index_items(items, "item") { return false; }
    var grants = dictionary<const u8[:], const u8[:]> {};
    g.edges.append("skill\tkind\tsource\tvia\n");
    g.table.append("{| class=\"wikitable sortable\"\n! Base item !! Granted skill\n");
    for id in m.ids {
        let page = m.pages.get(id); guard page else { return false; }
        if find(page, "|granted_skill") < 0 { continue; }
        var f = DraftFields {}; if !f.parse_fields(page) { return false; }
        let list = f.values.get("granted_skill"); guard list else { continue; }
        grants.insert(id, list[..]);
        for entry in split(list, ',') {
            let skill = trim(entry); if skill.len == 0 { return false; }
            let start = g.keys.len; g.keys.append(skill); g.mods.insert(g.keys[start..], true); format(g.edges, skill, "\tmodifier\t", id, "\t\n");
        }
    }
    for id in b.ids {
        let page = b.pages.get(id); guard page else { return false; }
        if find(page, "|implicit") < 0 { continue; }
        var f = DraftFields {}; if !f.parse_fields(page) { return false; }
        let name = f.values.get("name"); guard name else { return false; }
        for key in f.names {
            if !starts_with(key, "implicit") { continue; }
            let mod = f.values.get(key); guard mod else { return false; }
            let list = grants.get(mod); guard list else { continue; }
            for entry in split(list, ',') {
                let skill = trim(entry); let start = g.keys.len; g.keys.append(skill); g.items.insert(g.keys[start..], true);
                format(g.edges, skill, "\titem\t", id, "\t", mod[..], "\n");
                format(g.table, "|-\n| [[", name[..], "]] || {{sl|id=", skill, "}}\n");
            }
        }
    }
    g.table.append("|}\n"); return true;
}

fn related_skill(g: SkillSources&, id: u8[:], skill: u8[:], kind: u8[:], primary_ms: i64 = -1, effect_ms: i64 = -1) {
    if skill.len == 0 { abort(id); }
    let start = g.keys.len; g.keys.append(skill); g.linked.insert(g.keys[start..], true);
    format(g.edges, skill, "\t", kind, "\t", id, "\t");
    if primary_ms >= 0 && effect_ms >= 0 { format(g.edges, "primary cast ", primary_ms, " ms; commanded effect ", effect_ms, " ms"); }
    g.edges.push('\n');
}

// Location references and override mappings are evidence, not spawn guarantees.
fn monster_link(rows: u8[>..]&, monster: u8[:], kind: u8[:], target: u8[:], source: u8[:]) -> bool {
    if target == "NULL" { return true; } // Client sentinel: no specific area.
    if monster.len == 0 || target.len == 0 { return false; }
    format(rows, monster, "\t", kind, "\t", target, "\t", source, "\n");
    return true;
}

// Keep encounter edges in client order without scanning the entire locations
// export once per substitution. A pack and a boss may reference the same area.
struct AreaEdge { area: i64, kind: const u8[:], next: i64 = -1 }
root struct MonsterAreas {
    heads: i64[>..] = [], tails: i64[>..] = [], edges: AreaEdge[>..] = [],
}
fn start(index: MonsterAreas&, count: i64) {
    index.heads.resize(count, -1); index.tails.resize(count, -1);
}
// Area IDs are dense DAT rows. A fresh report number deduplicates area labels
// without deduplicating encounter edges or clearing the marks for each report.
fn each_area<F>(index: MonsterAreas&, monster: i64, report: i64, last_report: i64[:]) {
    var i = index.heads[monster];
    while i >= 0 {
        let edge = index.edges[i];
        let first = last_report[edge.area] != report;
        last_report[edge.area] = report;
        F(edge.area, edge.kind, first); i = edge.next;
    }
}
fn record(index: MonsterAreas&, monster: i64, area: i64, kind: u8[:]) {
    let last = index.tails[monster];
    if last < 0 { index.heads[monster] = index.edges.len; }
    else { index.edges[last].next = index.edges.len; }
    index.tails[monster] = index.edges.len;
    index.edges.push(AreaEdge { area, kind });
}

// Multiset subtraction: preserve repeated grants, ignore order-only changes.
fn extra_skills(out: u8[>..]&, skills: u8[:], other: u8[:]) {
    for skill, i in split(skills, ',') {
        if skill.len == 0 { continue; }
        var remaining = 0;
        for entry in split(other, ',') { if entry == skill { remaining++; } }
        for entry, j in split(skills, ',') { if j >= i { break; } if entry == skill { remaining--; } }
        if remaining > 0 { continue; }
        if out.len > 0 { out.append(", "); }
        out.append(skill);
    }
}
