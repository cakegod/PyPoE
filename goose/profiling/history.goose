namespace profiling;
import std;
import game from "../game";
import dictionary;
import std;

struct Alignment { valid: bool = false, moved: i64 = 0, removed: i64 = 0, added: i64 = 0 }
struct Move { before: i64, after: i64 }
struct Evidence { id: i64 = -1, support: i64 = 0, runner: i64 = 0, accept: bool = false }

// Foreign keys must first be translated by a separate declared-Id join.
struct Anchor { map: const i32[:], current: i64 }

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
fn changes(old: game::Table&, now: game::Table&, c: game::Column, mapping: i32[:], moves: Move[>..]&, stable: i32[>..]? = null) -> i64 {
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
            if m.before == m.after {
                same++;
                if stable && m.before <= 2147483647 && seen.insert(((m.before as u64) << 32) | (m.before as u64), true) { stable.push(m.before as i32); }
                continue;
            }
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

enum Delta { Same, Changed, Unknown }

// Compare ordered contents, never payload addresses or foreign ordinals.
fn compare_cell(old: game::Table&, row: i64, before: game::Column, now: game::Table&, hit: i64,
                after: game::Column, target: Anchor?) -> Delta {
    if before.encoding != after.encoding || (!target && after.kind == game::Kind.Ref) { return Delta.Unknown; }
    let a, ok = old.values(row, before); let b, valid = now.values(hit, after);
    if !ok || !valid { return Delta.Unknown; }
    if a.count != b.count {
        // A length change must not hide an invalid pointer or target.
        if target {
            for cells, side in [a, b] {
                let limit = if side == 0 { target.map.len } else { target.current };
                for i in cells.count {
                    let n = cells.integer(i);
                    if !cells.missing(i) && (n < 0 || n >= limit) { return Delta.Unknown; }
                }
            }
        } else if a.kind == game::Kind.Text {
            for i in a.count { let x, valid_x = old.string_at(a.integer(i)); if !valid_x { return Delta.Unknown; } }
            for i in b.count { let y, valid_y = now.string_at(b.integer(i)); if !valid_y { return Delta.Unknown; } }
        }
        return Delta.Changed;
    }
    if !target && a.kind != game::Kind.Text && a.data == b.data { return Delta.Same; }
    var result = Delta.Same;
    for i in a.count {
        if a.kind == game::Kind.Text {
            let x, left = old.string_at(a.integer(i)); let y, right = now.string_at(b.integer(i));
            if !left || !right { return Delta.Unknown; }
            if x[..] != y[..] { result = Delta.Changed; }
        } else if target {
            let x = a.integer(i); let y = b.integer(i);
            if (!a.missing(i) && (x < 0 || x >= target.map.len)) ||
               (!b.missing(i) && (y < 0 || y >= target.current)) { return Delta.Unknown; }
            if a.missing(i) != b.missing(i) || (!a.missing(i) && target.map[x] != y) { result = Delta.Changed; }
        } else if a.missing(i) != b.missing(i) || (!a.missing(i) &&
            a.data[i * a.size..(i + 1) * a.size] != b.data[i * b.size..(i + 1) * b.size]) { result = Delta.Changed; }
    }
    return result;
}

// Keep opaque fields in the evidence, not in the wiki review queue.
fn placeholder(name: u8[:]) -> bool {
    for prefix in ["Unknown", "Flag", "Data"] {
        if name.len <= prefix.len || !starts_with(name, prefix) { continue; }
        for ch in name[prefix.len..] { if ch < '0' || ch > '9' { return false; } }
        return true;
    }
    return false;
}

// A single matching pair is a necessary condition, not a prediction.
fn trace_row(map: const i32[:], before: i64, after: i64) -> const u8[:] {
    if before < 0 || before >= map.len { return "outside"; }
    if map[before] < 0 { return "removed"; }
    return if map[before] == after { "match" } else { "different" };
}

// Diagnostic only. Pack two bounded components losslessly. Validate both
// original key sets before translating either component across builds.
fn pair_index(t: game::Table&, a: game::Column, b: game::Column, first: i64, second: i64,
              keys: dictionary<u64, i32>&) -> bool {
    if t.count > 2147483647 { return false; }
    for row in t.count {
        let x = t.cells(row, a); let y = t.cells(row, b);
        if x.missing(0) || y.missing(0) { return false; }
        let left = x.integer(0); let right = y.integer(0);
        if left < 0 || left >= first || right < 0 || right >= second { return false; }
        if !keys.insert(((left as u64) << 32) | (right as u64), row as i32) { return false; }
    }
    return true;
}

fn pair_join(old: game::Table&, now: game::Table&, a: game::Column, b: game::Column,
             first: Anchor&, second: Anchor?, map: i32[>..]&) -> bool {
    let x = old.column(a.name); let y = old.column(b.name);
    if a.encoding != "ref|out" || a.encoding != x.encoding || b.encoding != y.encoding ||
       (second && b.encoding != "ref|out") || (!second && b.encoding != "int") { return false; }
    var prior = dictionary<u64, i32> {}; var current = dictionary<u64, i32> {};
    if !pair_index(old, x, y, first.map.len, if second { second.map.len } else { 2147483648 }, prior) ||
       !pair_index(now, a, b, first.current, if second { second.current } else { 2147483648 }, current) { return false; }
    for row in old.count {
        let left = old.cells(row, x); let right = old.cells(row, y);
        let l = first.map[left.integer(0)];
        let r = if second { second.map[right.integer(0)] as i64 } else { right.integer(0) };
        var hit: i32 = -1;
        if l >= 0 && r >= 0 {
            let dest = current.get(((l as u64) << 32) | (r as u64));
            if dest { hit = dest; }
        }
        map.push(hit);
    }
    return true;
}

// A source that kept its ordinal despite a moved target is a counterexample
// to the unchanged-identity hypothesis, not proof the declaration is wrong.
struct Counterexamples { agree: i64 = 0, disagree: i64 = 0, unknown: i64 = 0, first: i32 = -1, expected: i32 = -1 }
fn counterexamples(mapping: i32[:], stable: i32[:]) -> Counterexamples {
    var result = Counterexamples {};
    for id in stable {
        if id < 0 || id >= mapping.len || mapping[id] < 0 { result.unknown++; }
        else if mapping[id] == id { result.agree++; }
        else {
            if result.disagree == 0 { result.first = id; result.expected = mapping[id]; }
            result.disagree++;
        }
    }
    return result;
}

// Runs cover adjacent supplied observations, not the unobserved time between
// releases. Store the key once even if it disappears and later returns.
struct FactRun { fact: const u8[:], start: i64, stop: i64 }
root struct Timeline {
    build:  i64                          = 0, bytes: u8[>..] = [], runs: FactRun[>..] = [],
    latest: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
}
fn observe(s: Timeline&, fact: u8[:]) {
    let last = s.latest.get(fact);
    if last {
        if s.runs[last].stop >= s.build - 1 { s.runs[last].stop = s.build; return; }
        let prior = s.runs[last];
        s.latest.insert(prior.fact, s.runs.len);
        s.runs.push(FactRun { prior.fact, s.build, s.build });
    } else {
        let start = s.bytes.len; s.bytes.append(fact); let key = s.bytes[start..];
        s.latest.insert(key, s.runs.len); s.runs.push(FactRun { key, s.build, s.build });
    }
}

// The labels are only used after prediction. Uninformative and repeated
// signatures abstain on both sides, independently of encounter order.
root struct Shapes {
    bytes:  u8[>..]                      = [], signatures: const u8[:][>..] = [], labels: const u8[:][>..] = [],
    owners: dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
}
fn add_shape(s: Shapes&, label: u8[:], signature: u8[:]) {
    let at = s.bytes.len; s.bytes.append(label); s.labels.push(s.bytes[at..]);
    let start = s.bytes.len; s.bytes.append(signature); let key = s.bytes[start..];
    if key.len > 0 { s.owners.insert(key, if s.owners.contains(key) { -1 } else { s.signatures.len }); }
    s.signatures.push(key);
}
fn match_shape(s: Shapes&, row: i64, other: Shapes&) -> i64 {
    let key = s.signatures[row]; let here = s.owners.get(key);
    if !here || here < 0 { return -1; }
    let there = other.owners.get(key); if there { return there; }
    return -1;
}
