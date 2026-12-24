namespace profiling;
import std;
import dictionary;

// Patch-independent identities. A source depends on its target; literals are
// properties, not nodes. Preserve occurrences, including repeated modifier slots.
struct Facts { rows: u8[>..] = [] }
fn fact_id(out: u8[>..]&, kind: u8[:], id: u8[:]) {
    if id.len == 0 || contains(id, '\t') || contains(id, '\n') || contains(id, '\r') { abort(kind); }
    format(out, kind, ":", id);
}
fn fact_link(f: Facts&, kind: u8[:], id: u8[:], rel: u8[:], target: u8[:], key: u8[:]) {
    fact_id(f.rows, kind, id); format(f.rows, "\t", rel, "\t"); fact_id(f.rows, target, key); f.rows.push('\n');
}
fn note(f: Facts&, kind: u8[:], id: u8[:], field: u8[:], value: u8[:]) {
    if value.len == 0 { return; }
    fact_id(f.rows, kind, id); format(f.rows, "\t", field, "\t=");
    for ch in value { f.rows.push(if ch == '\t' || ch == '\n' || ch == '\r' { ' ' } else { ch }); }
    f.rows.push('\n');
}
fn attributes(f: Facts&, kind: u8[:], id: u8[:], fields: DraftFields&) {
    for key in fields.names {
        let v = fields.values.get(key); guard v else { abort(key); }
        if starts_with(key, "stat") && ends_with(key, "_id") {
            f.fact_link(kind, id, key[..key.len-3], "Stat", v);
        } else if key == "name" || key == "stat_text" || (starts_with(key, "stat") && (ends_with(key, "_min") || ends_with(key, "_max") || ends_with(key, "_value"))) {
            f.note(kind, id, key, v);
        } else if key == "granted_skill" {
            for entry in split(v[..], ',') { f.fact_link(kind, id, "grants", "Skill", trim(entry)); }
        }
    }
}

// Own the indexes only. All slices refer to an immutable snapshot buffer.
root struct Snapshot {
    graph: Graph&,
    nodes: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    names: const u8[:][>..] = [],
    counts: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    records: const u8[:][>..] = [],
}
fn intern(s: Snapshot&, name: u8[:]) -> i32 {
    let found = s.nodes.get(name); if found { return found; }
    let n = s.names.len as i32;
    s.nodes.insert(name, n); s.names.push(name);
    return n;
}
fn load_facts(s: Snapshot&, text: u8[:]) -> bool {
    for row in split(text, '\n') {
        if row.len == 0 { continue; }
        let source, rest, ok = split_once(row, '\t'); let label, target, valid = split_once(rest, '\t');
        if !ok || !valid || find(source, ":") <= 0 || label.len == 0 || target.len < 2 || contains(target, '\t') { return false; }
        let repeated = s.counts.get(row);
        if repeated { repeated++; continue; }
        s.counts.insert(row, 1); s.records.push(row);
        s.intern(source);
        if target[0] != '=' {
            if find(target, ":") <= 0 { return false; }
            s.intern(target);
        }
    }
    if s.names.len == 0 { return false; }
    s.graph.table(s.names.len); s.graph.relation(0, 0, 0);
    for row, i in s.records {
        let source, rest, ok = split_once(row, '\t'); let label, target, valid = split_once(rest, '\t');
        if target[0] != '=' { s.graph.add(s.intern(source), s.intern(target), i); }
    }
    return s.graph.valid();
}

// Compare multisets rather than row positions. Walk each patch independently:
// a removed dependency cannot form part of a path through a newly added edge.
fn differences(s: Snapshot&, other: Snapshot&, side: u8[:], delta: u8[>..]&, impact: u8[>..]&) {
    var roots: i32[>..] = [];
    for row in s.records {
        let count = s.counts.get(row); guard count else { abort(row); }
        let match_count = other.counts.get(row);
        var n: i64 = count; if match_count { n -= match_count; }
        if n <= 0 { continue; }
        format(delta, side, "\t", n, "\t", row, "\n");
        let source, rest, ok = split_once(row, '\t'); roots.push(s.intern(source));
    }
    s.graph.impact_many(roots, s.names.len) { node, depth, via =>
        format(impact, side, "\t", depth, "\t", s.names[node], "\t", s.names[via], "\n");
    };
}

// Record contiguous equal raw values once. A missing level must break a run.
struct LevelSeries {
    first: i64 = -1, last: i64 = -1, value: i64 = 0, text: u8[>..] = [],
}
fn finish_run(s: LevelSeries&) {
    if s.first < 0 { return; }
    if s.text.len > 0 { s.text.append(", "); }
    format(s.text, s.first);
    if s.first != s.last { format(s.text, "-", s.last); }
    format(s.text, ":", s.value);
}
fn point(s: LevelSeries&, level: i64, value: i64) {
    if level < 0 { abort("negative skill level"); }
    if s.first < 0 || level != s.last + 1 || value != s.value {
        s.finish_run(); s.first = level; s.value = value;
    }
    s.last = level;
}
fn flush(s: LevelSeries&, f: Facts&, kind: u8[:], id: u8[:], field: u8[:]) {
    s.finish_run(); f.note(kind, id, field, s.text);
}
