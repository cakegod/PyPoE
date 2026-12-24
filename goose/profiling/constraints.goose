namespace profiling;
import std;
import dictionary;

// Each line is a disjunction; all lines are required. No closed-world
// assumption about a missing game fact: only an explicit ! negates it.
root struct Conditions {
    symbols:    dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    labels:     const u8[:][>..]             = [], clauses: const u8[:][>..] = [],
    offsets:    i32[>..]                     = [], terms: i32[>..] = [], active: bool[>..] = [],
    assignment: i32[>..]                     = [], trail: i32[>..] = [], work: i64 = 0,
}
fn read_conditions(p: Conditions&, text: u8[:]) -> bool {
    p.offsets.push(0); p.assignment.push(0);
    for line in split(text, '\n') {
        let fields = words(line); if fields.len == 0 { continue; }
        if p.clauses.len >= 4096 || fields.len > 256 { return false; }
        for token in fields {
            let negative = token[0] == '!'; let name = if negative { token[1..] } else { token };
            if name.len == 0 || name[0] == '!' { return false; }
            p.symbols.update(name, p.assignment.len as i32) { id =>
                if id == p.assignment.len { p.labels.push(name); p.assignment.push(0); }
                p.terms.push(if negative { -id } else { id });
            };
        }
        p.clauses.push(line); p.active.push(true); p.offsets.push(p.terms.len as i32);
    }
    return p.labels.len > 0 && p.labels.len <= 256;
}
fn decide(p: Conditions&, term: i32) {
    let id = abs(term); p.trail.push(id); p.assignment[id] = if term > 0 { 1 } else { -1 };
}
fn undo(p: Conditions&, size: i64) {
    while p.trail.len > size { let id = p.trail.pop(); p.assignment[id] = 0; }
}
recursive fn search_conditions(p: Conditions&) -> bool {
    var branch: i32 = 0;
    loop {
        branch = 0; var forced = false;
        for active, i in p.active {
            if !active { continue; }
            var choices = 0; var last: i32 = 0;
            for t in p.terms[p.offsets[i]..p.offsets[i + 1]] {
                p.work++; if p.work > 50000000 { abort("condition search budget"); }
                let a = p.assignment[abs(t)];
                if a == 0 { choices++; last = t; if branch == 0 { branch = t; } }
                else if (a > 0) == (t > 0) { choices = -1; break; }
            }
            if choices == 0 { return false; }
            if choices == 1 { p.decide(last); forced = true; }
        }
        if !forced { break; }
    }
    if branch == 0 { return true; }
    let base = p.trail.len;
    for t in [branch, -branch] { p.decide(t); if p.search_conditions() { return true; } p.undo(base); }
    return false;
}
fn solve(p: Conditions&) -> bool { p.undo(0); return p.search_conditions(); }
fn minimize(p: Conditions&) {
    for i in p.active.len { p.active[i] = false; if p.solve() { p.active[i] = true; } }
}
