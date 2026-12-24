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
    let id: i32& = s.nodes.get_or_insert(name, -1);
    if id < 0 {
        if s.names.len >= 2147483647 { abort("graph row limit"); }
        id = s.names.len as i32;
        s.names.push(name); s.graph.heads.push(Heads {});
    }
    return id;
}
fn load_facts(s: Snapshot&, text: u8[:]) -> bool {
    // All entities share one table. Interning a name creates its graph row, so
    // an edge can be linked immediately without saving and reparsing the input.
    s.graph.table(0); s.graph.relation(0, 0, 0);
    var tail: const u8[:] = text;
    while tail.len > 0 {
        let row, next, more = split_once(tail, '\n'); tail = next;
        if row.len == 0 { continue; }
        let source, rest, ok = split_once(row, '\t'); let label, target, valid = split_once(rest, '\t');
        if !ok || !valid || find(source, ":") <= 0 || label.len == 0 || target.len < 2 || contains(target, '\t') { return false; }
        let count: i64& = s.counts.get_or_insert(row, 0);
        count++; if count > 1 { continue; }
        let src = s.intern(source);
        if target[0] != '=' {
            if find(target, ":") <= 0 { return false; }
            let dst = s.intern(target);
            s.graph.add(src, dst, s.records.len);
        }
        s.records.push(row);
    }
    return s.names.len > 0 && s.graph.valid();
}

// Compare multisets rather than row positions. Walk each patch independently:
// a removed dependency cannot form part of a path through a newly added edge.
fn differences(s: Snapshot&, other: Snapshot&, side: u8[:], delta: u8[>..]&, impact: u8[>..]&, skill_paths: u8[>..]? = null) {
    var roots: i32[>..] = [];
    for row in s.records {
        let count = s.counts.get(row); guard count else { abort(row); }
        let match_count = other.counts.get(row);
        var n: i64 = count; if match_count { n -= match_count; }
        if n <= 0 { continue; }
        format(delta, side, "\t", n, "\t", row, "\n");
        let source, rest, ok = split_once(row, '\t'); roots.push(s.intern(source));
    }
    // Do not stop an article path at a re-rendered gem when an underlying
    // skill or stat-set change is reachable. Keep the general BFS unchanged.
    if skill_paths {
        var skills: i32[>..] = [];
        for root in roots {
            if starts_with(s.names[root], "Skill:") || starts_with(s.names[root], "StatSet:") { skills.push(root); }
        }
        s.graph.impact_many(skills, s.names.len) { node, depth, via =>
            format(skill_paths, side, "\t", depth, "\t", s.names[node], "\t", s.names[via], "\n");
        };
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

// A revision is an observation, not a game change. Apply the same overlay on
// both sides, so revision numbers and holds never become patch change seeds.
fn article_facts(f: Facts&, text: u8[:]) -> bool {
    var seen = dictionary<const u8[:], bool> {};
    for row, i in split(text, '\n') {
        if i == 0 { if row != "article\trevision\tdraft\thold" { return false; } continue; }
        if row.len == 0 { continue; }
        let fields = split(row, '\t'); if fields.len != 4 { return false; }
        let title = fields[0]; let id = fields[2];
        let rev, ok = parse_int(fields[1]);
        if !ok || rev <= 0 || title.len == 0 || seen.contains(title) || !starts_with(id, "Metadata/") || !contains(id, '#') { return false; }
        seen.insert(title, true);
        f.fact_link("Article", title, "draft", "Gem", id);
        f.note("Article", title, "revision", fields[1]);
        f.note("Article", title, "hold", fields[3]);
    }
    return seen.count > 0;
}

// Exact case and word boundaries: Arc is not Arctic Armour. This is mention
// evidence only; even an exact match may describe a different actor or effect.
fn mentions(line: u8[:], title: u8[:]) -> bool {
    fn word_char(c: u8) -> bool { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_'; }
    if title.len == 0 { return false; }
    var start = 0;
    while start < line.len {
        let at = find(line[start..], title); if at < 0 { break; }
        let first = start + at; let end = first + title.len;
        if (first == 0 || !word_char(line[first-1])) && (end == line.len || !word_char(line[end])) { return true; }
        start = end;
    }
    return false;
}

// A wiki copy of the release notes is not independent confirmation. Keep its
// revision and exact matching bullet, and refuse a snapshot of another release.
fn version_bullets(raw: u8[:], patch: u8[:], bullets: u8[>..]&) -> i64 {
    var revision: i64 = 0; var count = 0;
    let valid = wiki_snapshot(raw) { title, rev, content =>
        count++;
        if starts_with(title, "Version ") {
            let version = title[8..];
            if version == patch || starts_with(patch, str(version, ".")) {
                revision = rev;
                for line in split(content, '\n') {
                    if starts_with(line, "*") { format(bullets, trim(line[1..]), "\n"); }
                }
            }
        }
    };
    return if valid && count == 1 && bullets.len > 0 { revision } else { 0 };
}

fn article_paths(articles: u8[:], impact: u8[:], notes: u8[:], revision: i64, report: u8[>..]&, skill_paths: u8[:] = "") {
    report.append("article\trevision\thold\tprevious_path\tcurrent_path\tnotes_revision\tname_evidence\tfirst_mention\n");
    if articles.len == 0 { return; }
    var before = dictionary<const u8[:], const u8[:]> {};
    var after = dictionary<const u8[:], const u8[:]> {};
    var old_skills = dictionary<const u8[:], const u8[:]> {};
    var new_skills = dictionary<const u8[:], const u8[:]> {};
    for row in split(skill_paths, '\n') {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        if fields[0] == "removed" { old_skills.insert(fields[2], fields[3]); }
        else { new_skills.insert(fields[2], fields[3]); }
    }
    for row, i in split(impact, '\n') {
        if i == 0 || row.len == 0 { continue; }
        let fields = split(row, '\t');
        if fields[0] == "removed" { before.insert(fields[2], fields[3]); }
        else { after.insert(fields[2], fields[3]); }
    }
    fn trace(index: dictionary<const u8[:], const u8[:]> &, id: u8[:]) {
        let start = index.get(id); guard start else { return; }
        var key: const u8[:] = start[..]; report.append(key);
        for i in index.count {
            let parent = index.get(key); guard parent else { break; }
            report.append(" → ");
            report.append(parent); key = parent[..];
        }
    }
    let lines = split(notes, '\n');
    for row, i in split(articles, '\n') {
        if i == 0 || row.len == 0 { continue; }
        let fields = split(row, '\t'); let title = fields[0]; let id = str("Article:", title);
        if !before.contains(id) && !after.contains(id) { continue; }
        format(report, title, "\t", fields[1], "\t", fields[3], "\t");
        if old_skills.contains(id) { trace(old_skills, id); } else { trace(before, id); }
        report.push('\t');
        if new_skills.contains(id) { trace(new_skills, id); } else { trace(after, id); }
        format(report, "\t", revision, "\t");
        var found = false;
        for line in lines {
            if mentions(line, title) {
                report.append("Name mention\t");
                for c in line { report.push(if c == '\t' || c == '\r' { ' ' } else { c }); }
                found = true; break;
            }
        }
        if !found { report.append(if revision > 0 { "No exact name\t" } else { "Not checked\t" }); }
        report.push('\n');
    }
}
