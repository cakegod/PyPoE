namespace profiling;
import game from "../game";
import dictionary;
import std;

struct Alignment { valid: bool = false, moved: i64 = 0, removed: i64 = 0, added: i64 = 0 }
struct Move { before: i64, after: i64 }
struct Evidence { id: i64 = -1, support: i64 = 0, runner: i64 = 0, accept: bool = false }

// Foreign keys must first be translated by a separate declared-Id join.
struct Anchor { map: i32[:], current: i64 }

// Reject incomplete, ambiguous or blank keys. Never use raw FK ordinals
// as identities, even if they happen to be unique in both builds.
fn align(old: game::Table&, now: game::Table&, mapping: i32[>..]&, name: u8[:] = "Id", anchor: Anchor? = null) -> Alignment {
    let a = old.column(name); let b = now.column(name);
    if a.many || a.encoding != b.encoding || now.count > 2147483647 ||
        (a.kind != game::Kind.Text && a.kind != game::Kind.Signed && a.kind != game::Kind.Unsigned && a.kind != game::Kind.Ref) { return Alignment {}; }
    if a.kind == game::Kind.Ref {
        guard anchor else { return Alignment {}; }
        if a.encoding != "ref|out" { return Alignment {}; }
        for row in old.count {
            let cell = old.cells(row, a);
            let n = cell.integer(0);
            if n < 0 || n >= anchor.map.len { return Alignment {}; }
        }
        for row in now.count {
            let cell = now.cells(row, b);
            let n = cell.integer(0);
            if n < 0 || n >= anchor.current { return Alignment {}; }
        }
    } else if anchor { return Alignment {}; }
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
        } else {
            let cell = old.cells(row, a);
            let n = cell.integer(0);
            if anchor {
                let translated = anchor.map[n];
                if translated >= 0 { hit = right.lookup(translated); }
            } else { hit = right.lookup(n); }
        }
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

struct Agreement { retained: i64 = 0, predicted: i64 = 0, correct: i64 = 0, moved: i64 = 0, recovered: i64 = 0 }

fn agreement(known: i32[:], guess: i32[:]) -> Agreement {
    var result = Agreement {};
    for hit, i in known {
        if guess[i] >= 0 { result.predicted++; }
        if hit < 0 { continue; }
        result.retained++;
        if hit != i { result.moved++; }
        if guess[i] == hit {
            result.correct++;
            if hit != i { result.recovered++; }
        }
    }
    return result;
}

fn usable(matches: i64, smaller: i64) -> bool {
    return matches >= 3 && 5 * matches >= 4 * smaller;
}

fn metadata_paths(t: game::Table&, c: game::Column) -> bool {
    for row in t.count {
        let value, ok = t.text(row, c);
        if !ok || !starts_with(value, "Metadata/") { return false; }
    }
    return t.count > 0;
}
