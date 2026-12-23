namespace profiling;
import game from "../game";
import dictionary;
import std;

struct Alignment { valid: bool = false, moved: i64 = 0, removed: i64 = 0, added: i64 = 0 }
struct Move { before: i64, after: i64 }
struct Evidence { id: i64 = -1, support: i64 = 0, runner: i64 = 0, accept: bool = false }

// The caller verifies the unique declaration in both schemas. Reject the
// entire join if either actual key set is incomplete, ambiguous or blank.
fn align(old: game::Table&, now: game::Table&, mapping: i32[>..]&) -> Alignment {
    let a = old.column("Id"); let b = now.column("Id");
    if a.many || a.encoding != b.encoding || now.count > 2147483647 ||
        (a.kind != game::Kind.Text && a.kind != game::Kind.Signed && a.kind != game::Kind.Unsigned) { return Alignment {}; }
    var left = game::RowIndex {}; var right = game::RowIndex {};
    if !left.build(old, a) || !right.build(now, b) || left.count() != old.count || right.count() != now.count ||
        left.names.contains("") || right.names.contains("") { return Alignment {}; }
    var result = Alignment { true, 0, 0, now.count };
    for row in old.count {
        var hit = -1;
        if a.kind == game::Kind.Text {
            let key, ok = old.text(row, a);
            if !ok { abort("inconsistent historical key"); }
            hit = right.lookup(key);
        } else { let cell = old.cells(row, a); hit = right.lookup(cell.integer(0)); }
        mapping.push(hit as i32);
        if hit < 0 { result.removed++; }
        else { result.added--; if hit != row { result.moved++; } }
    }
    return result;
}

// Match source rows by ID, never by ordinal. A changed list length makes
// positions ambiguous. Repeated references cannot multiply the evidence.
fn changes(old: game::Table&, now: game::Table&, c: game::Column, mapping: i32[:], moves: Move[>..]&) -> i64 {
    let previous = old.column(c.name);
    if previous.encoding != c.encoding { return -1; }
    var same = 0;
    var seen = dictionary<u64, bool> {};
    for hit, row in mapping {
        if hit < 0 { continue; }
        let a, ok = old.values(row, previous); let b, valid = now.values(hit, c);
        if !ok || !valid || a.count != b.count { continue; }
        for i in a.count {
            if a.missing(i) || b.missing(i) { continue; }
            let m = Move { a.integer(i), b.integer(i) };
            if m.before < 0 || m.after < 0 { continue; }
            if m.before == m.after { same++; continue; }
            if m.before > 0xffffffff || m.after > 0xffffffff { continue; }
            let pair = ((m.before as u64) << 32) | (m.after as u64);
            if seen.insert(pair, true) { moves.push(m); }
        }
    }
    return same;
}

// Only changed indices can support a target. Missing old identities do not
// vote, but still count against the fraction of changes explained.
fn movement(rows: i64[:], ends: i64[:], mapping: i32[:], moves: Move[:], source: i64, high: i64) -> Evidence {
    var result = Evidence {};
    var at = 0;
    for end, id in ends {
        let start = at; at = end;
        if id == source || rows[id] <= high || start == end { continue; }
        var matches = 0;
        for m in moves {
            if m.before < end - start && mapping[start + m.before] == m.after { matches++; }
        }
        if matches > result.support {
            result.runner = result.support; result.support = matches; result.id = id;
        } else { result.runner = max(result.runner, matches); }
    }
    result.accept = result.support >= 3 && result.support >= result.runner + 2 && result.support * 5 >= moves.len * 4;
    return result;
}

// Move the selected candidate to the front without duplicating it or
// disturbing ties among the original runners-up.
fn promote(g: Guess&, id: i64) {
    var at = 0;
    while at < 5 && g.top[at].id != id { at++; }
    let score = g.top[0].score + 1.0;
    while at > 0 { g.top[at] = g.top[at - 1]; at--; }
    g.top[0] = Candidate { id, score };
    g.accept = true;
}
