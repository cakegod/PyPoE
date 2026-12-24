namespace profiling;
import std;
import dictionary;

// Read the run-length encoding written by LevelSeries. Never interpolate gaps.
struct SpanValue { first: i64, last: i64, value: i64 }
fn read_runs(text: u8[:], rows: SpanValue[>..]&) -> bool {
    for entry in split(text, ',') {
        let levels, v, ok = split_once(trim(entry), ':');
        let low, high, range = split_once(levels, '-');
        let first, a = parse_int(low); let last, b = parse_int(if range { high } else { low });
        let value, c = parse_int(v);
        if !ok || !a || !b || !c || first < 0 || last < first || last > 2147483647 || (rows.len > 0 && rows[rows.len - 1].last >= first) { return false; }
        rows.push(SpanValue { first, last, value });
    }
    return rows.len > 0;
}
fn curve_change(before: u8[:], after: u8[:]) -> const u8[:] {
    var a: SpanValue[>..] = []; var b: SpanValue[>..] = [];
    if !read_runs(before, a) || !read_runs(after, b) { return ""; }
    var up = false; var down = false;
    var i = 0; var j = 0;
    while i < a.len && j < b.len {
        if a[i].first != b[j].first { return ""; }
        up = up || a[i].value < b[j].value;
        down = down || a[i].value > b[j].value;
        let end = min(a[i].last, b[j].last);
        if a[i].last == end { i++; } else { a[i].first = end + 1; }
        if b[j].last == end { j++; } else { b[j].first = end + 1; }
    }
    if i != a.len || j != b.len { return ""; }
    if up { return if down { "mixed" } else { "increased" }; }
    return if down { "decreased" } else { "" };
}

fn edge_field(s: Snapshot&, edge: Edge) -> const u8[:] {
    let source, rest, ok = split_once(s.records[edge.element], '\t');
    let label, target, valid = split_once(rest, '\t'); return label;
}
fn has_type(s: Snapshot&, entity: u8[:], role: u8[:], target: u8[:]) -> bool {
    let node = s.nodes.get(entity); guard node else { return false; }
    var found = false;
    s.graph.each(node, false) { e =>
        if s.names[e.dst] == target {
            let field, index, numbered = split_once(s.edge_field(e), ' ');
            if field == role { found = true; }
        }
    };
    return found;
}

struct Shift { entity: const u8[:], field: const u8[:], value: const u8[:], added: bool }
struct Operation { kind: const u8[:], key: const u8[:], entity: const u8[:], role: const u8[:], before: const u8[:], after: const u8[:] }
// Compare membership, not numbered positions. An added type from a support
// and the same type on an active skill belong together, with different roles.
fn change_groups(old: Snapshot&, now: Snapshot&, delta: u8[:], out: u8[>..]&) {
    out.append("entities\toperation\tproperty\tentity\trole\tprevious\tcurrent\n");
    var scalars: Shift[>..] = []; var ops: Operation[>..] = [];
    for row, i in split(delta, '\n') {
        if i == 0 || row.len == 0 { continue; }
        let c = split(row, '\t'); let id = c[2]; let key = c[3]; let v = c[4]; let added = c[0] == "added";
        if (!starts_with(id, "Skill:") && !starts_with(id, "StatSet:")) || !old.nodes.contains(id) || !now.nodes.contains(id) { continue; }
        if starts_with(v, "=") && c[1] == "1" { scalars.push(Shift { id, key, v[1..], added }); continue; }
        if !starts_with(v, "Mechanic:") { continue; }
        let role, index, numbered = split_once(key, ' ');
        if role != "ActiveSkillTypes" && role != "AddedActiveSkillTypes" && role != "MinionActiveSkillTypes" && role != "AddedMinionActiveSkillTypes" { continue; }
        if (added && !old.has_type(id, role, v)) || (!added && !now.has_type(id, role, v)) {
            ops.push(Operation { c[0], v, id, role, if added { "" } else { v }, if added { v } else { "" } });
        }
    }
    sort(scalars) { a, b => if a.entity != b.entity { compare(a.entity, b.entity) < 0 } else { compare(a.field, b.field) < 0 } };
    var at = 0;
    while at < scalars.len {
        let start = at; let a = scalars[at];
        while at < scalars.len && scalars[at].entity == a.entity && scalars[at].field == a.field { at++; }
        if at != start + 2 { continue; }
        let b = scalars[start + 1]; if a.added == b.added { continue; }
        let low = if a.added { b.value } else { a.value }; let high = if a.added { a.value } else { b.value };
        let x, valid = parse_int(low); let y, ok = parse_int(high);
        let kind = if valid && ok { if x < y { "increased" } else { "decreased" } } else { curve_change(low, high) };
        if kind.len > 0 { ops.push(Operation { kind, a.field, a.entity, "value", low, high }); }
    }
    sort(ops) { a, b =>
        if a.key != b.key { compare(a.key, b.key) < 0 } else if a.kind != b.kind { compare(a.kind, b.kind) < 0 } else if a.entity != b.entity { compare(a.entity, b.entity) < 0 } else { compare(a.role, b.role) < 0 }
    };
    at = 0;
    while at < ops.len {
        let start = at; let a = ops[at]; var n = 0;
        while at < ops.len && ops[at].key == a.key && ops[at].kind == a.kind {
            if at == start || ops[at].entity != ops[at - 1].entity { n++; }
            at++;
        }
        if n < 2 { continue; }
        for r in ops[start..at] { format(out, n, "\t", r.kind, "\t", r.key, "\t", r.entity, "\t", r.role, "\t", r.before, "\t", r.after, "\n"); }
    }
}

// A reviewed topic is a navigation aid, not proof of infliction or support.
// Link only identifiers that actually occur in this client's source tables.
root struct TopicRules {
    stats:     dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
    mechanics: dictionary<const u8[:], const u8[:]> = dictionary<const u8[:], const u8[:]> {},
}
fn load_topics(t: TopicRules&) {
    for row in split(embed_file("../data/mechanic-topics.tsv"), '\n') {
        if row.len == 0 { continue; }
        let c = split(row, '\t');
        if c.len != 3 || c[0].len == 0 || c[2].len == 0 { abort(row); }
        if c[1] == "Stat" { if !t.stats.insert(c[2], c[0]) { abort(row); } }
        else if c[1] == "Mechanic" { if !t.mechanics.insert(c[2], c[0]) { abort(row); } }
        else { abort(row); }
    }
}
fn topic_link(t: TopicRules&, f: Facts&, kind: u8[:], id: u8[:]) {
    let name = if kind == "Stat" { t.stats.get(id) } else { t.mechanics.get(id) };
    if name { f.fact_link(kind, id, "curated topic", "Topic", name); }
}
