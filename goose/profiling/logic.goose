namespace profiling;
import std;
import dictionary;

// Function-free positive rules over binary predicates. A ground term is an
// AND of input row IDs; a head is the OR of its terms and its base evidence.
struct Triple { p: i32, a: i32, b: i32 }
fn hash(t: Triple) -> u64 { hash_mix(((t.p as u64) << 32) | (t.a as u64)) ^ hash_mix(t.b as u64) }
struct Clause { head: Triple, start: i32, size: i32 }
struct Tuple {
    key:  Triple, base: i32 = 0, live: bool = false, dirty: bool = false,
    left: i32               = -1, right: i32 = -1, all: i32 = -1, proof: i32 = -1, use: i32 = -1,
}
struct Term { rule: i32, head: i32, first: i32, next: i32 }
struct Premise { row: i32, head: i32, next: i32 }
root struct Logic {
    arena:      u8[>..]                      = [], symbols: const u8[:][>..] = [], names: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    predicates: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    clauses:    Clause[>..]                  = [], atoms: Triple[>..] = [], rows: Tuple[>..] = [],
    index:      dictionary<Triple, i32>      = dictionary<Triple, i32> {},
    left:       dictionary<u64, i32>         = dictionary<u64, i32> {}, right: dictionary<u64, i32> = dictionary<u64, i32> {},
    heads:      dictionary<i32, i32>         = dictionary<i32, i32> {}, terms: Term[>..] = [], inputs: Premise[>..] = [],
    cursor:     i64                          = 0, work: i64 = 0,
}
fn symbol(db: Logic&, token: u8[:]) -> i32 {
    let known = db.names.get(token); if known { return known; }
    let at = db.arena.len; db.arena.append(token); let key = db.arena[at..];
    let id = db.symbols.len as i32; db.names.insert(key, id); db.symbols.push(key); return id;
}
fn program(db: Logic&, text: u8[:]) -> bool {
    for line in split(text, '\n') {
        let fields = words(line); if fields.len == 0 { continue; }
        if fields.len < 6 || fields.len % 3 != 0 || fields.len > 51 || db.clauses.len >= 256 { return false; }
        let start = db.atoms.len; var bound: u64 = 0; var needed: u64 = 0;
        var head = Triple { 0, 0, 0 };
        for i in fields.len / 3 {
            let name = fields[3 * i]; if starts_with(name, "?") { return false; }
            let p = db.symbol(name); db.predicates.insert(db.symbols[p], p);
            if name == "!" || starts_with(name, "!!") { return false; }
            let opposite = if name[0] == '!' { db.symbol(name[1..]) } else { db.symbol(str("!", name)) };
            db.predicates.insert(db.symbols[opposite], opposite);
            var args: i32[2] = [0; 2];
            for k in 2 {
                let field = fields[3 * i + k + 1];
                if field[0] == '?' {
                    if field.len != 2 || field[1] < 'a' || field[1] > 'z' { return false; }
                    let n = (field[1] - 'a') as i32; args[k] = -1 - n;
                    if i == 0 { needed |= (1 as u64) << n; } else { bound |= (1 as u64) << n; }
                } else { args[k] = db.symbol(field); }
            }
            let atom = Triple { p, args[0], args[1] };
            if i == 0 { head = atom; } else { db.atoms.push(atom); }
        }
        if (bound & needed) != needed { return false; }
        db.clauses.push(Clause { head, start as i32, (db.atoms.len - start) as i32 });
    }
    return db.clauses.len > 0;
}
fn lookup(db: Logic&, p: u8[:], a: u8[:], b: u8[:]) -> i32 {
    let x = db.names.get(p); let y = db.names.get(a); let z = db.names.get(b);
    if x && y && z { let id = db.index.get(Triple { x, y, z }); if id { return id; } }
    return -1;
}
fn pair_key(p: i32, value: i32) -> u64 { ((p as u64) << 32) | (value as u64) }
fn tuple(db: Logic&, key: Triple) -> i32 {
    let existing = db.index.get(key); if existing { return existing; }
    if db.rows.len >= 4000000 { abort("rule tuple budget"); }
    let id = db.rows.len as i32; var t = Tuple { key };
    db.index.insert(key, id);
    db.left.update(pair_key(key.p, key.a), -1) { prev => t.left = prev; prev = id; };
    db.right.update(pair_key(key.p, key.b), -1) { prev => t.right = prev; prev = id; };
    db.heads.update(key.p, -1) { prev => t.all = prev; prev = id; };
    db.rows.push(t); return id;
}
fn ingest(db: Logic&, text: u8[:]) -> bool {
    var tail: const u8[:] = text;
    while tail.len > 0 {
        let line, rest, more = split_once(tail, '\n'); tail = rest; if line.len == 0 { continue; }
        let a, rhs, ok = split_once(line, '\t'); let p, b, valid = split_once(rhs, '\t');
        if !ok || !valid || a.len == 0 || p.len == 0 || b.len == 0 || contains(b, '\t') || contains(line, '\r') { return false; }
        let pred = db.predicates.get(p); if !pred { continue; }
        let id = db.tuple(Triple { pred, db.symbol(a), db.symbol(b) });
        db.rows[id].base++; db.rows[id].live = true;
    }
    return true;
}
struct Binding { slots: i32[26] = [-1; 26], used: i32[16] = [-1; 16] }
fn value(b: Binding&, x: i32) -> i32 { if x >= 0 { x } else { b.slots[-1 - x] } }
fn bind_slot(b: Binding&, x: i32, n: i32) -> bool {
    if x >= 0 { return x == n; }
    let i = -1 - x; if b.slots[i] < 0 { b.slots[i] = n; } return b.slots[i] == n;
}
fn unify(b: Binding&, a: Triple, key: Triple) -> bool { a.p == key.p && b.bind_slot(a.a, key.a) && b.bind_slot(a.b, key.b) }
fn support(db: Logic&, rule: i32, b: Binding&) {
    let c = db.clauses[rule]; let h = c.head;
    if db.inputs.len + c.size > 8000000 { abort("proof budget"); }
    let id = db.tuple(Triple { h.p, b.value(h.a), b.value(h.b) });
    let t = Term { rule, id, db.inputs.len as i32, db.rows[id].proof };
    db.rows[id].proof = db.terms.len as i32; db.terms.push(t);
    for i in c.size as i64 {
        let row = b.used[i]; db.inputs.push(Premise { row, id, db.rows[row].use }); db.rows[row].use = (db.inputs.len - 1) as i32;
    }
}
// Fire each grounding exactly once, on insertion of the last premise. Break
// repeated-ID ties by the rightmost atom, including recursive self joins.
recursive fn join_rule(db: Logic&, rule: i32, pivot: i64, row: i32, at: i64, b: Binding&) {
    let c = db.clauses[rule];
    if at == c.size { db.support(rule, b); return; }
    if at == pivot { db.join_rule(rule, pivot, row, at + 1, b); return; }
    let a = db.atoms[c.start + at]; let x = b.value(a.a); let y = b.value(a.b);
    var id: i32 = -1;
    if x >= 0 && y >= 0 { let hit = db.index.get(Triple { a.p, x, y }); if hit { id = hit; } }
    else if x >= 0 { let hit = db.left.get(pair_key(a.p, x)); if hit { id = hit; } }
    else if y >= 0 { let hit = db.right.get(pair_key(a.p, y)); if hit { id = hit; } }
    else { let hit = db.heads.get(a.p); if hit { id = hit; } }
    while id >= 0 {
        db.work++; if db.work > 50000000 { abort("join budget"); }
        let t = db.rows[id];
        if id < row || (id == row && at < pivot) {
            var next = b;
            if next.unify(a, t.key) { next.used[at] = id; db.join_rule(rule, pivot, row, at + 1, next); }
        }
        if x >= 0 && y >= 0 { break; }
        id = if x >= 0 { t.left } else if y >= 0 { t.right } else { t.all };
    }
}
fn ready(db: Logic&, id: i32) -> bool {
    if db.rows[id].base > 0 { return true; }
    var i = db.rows[id].proof;
    while i >= 0 {
        let t = db.terms[i]; var ok = true;
        for j in db.clauses[t.rule].size as i64 { if !db.rows[db.inputs[t.first + j].row].live { ok = false; break; } }
        if ok { return true; } i = t.next;
    }
    return false;
}
fn close_rules(db: Logic&) {
    while db.cursor < db.rows.len {
        let row = db.cursor as i32; db.cursor++;
        for c, i in db.clauses {
            for pivot in c.size as i64 {
                var b = Binding {};
                if b.unify(db.atoms[c.start + pivot], db.rows[row].key) {
                    b.used[pivot] = row; db.join_rule(i as i32, pivot, row, 0, b);
                }
            }
        }
    }
    var seeds: i32[>..] = [];
    for t, i in db.rows { if t.base > 0 { seeds.push(i as i32); } }
    db.propagate(seeds);
}
fn propagate(db: Logic&, queue: i32[>..]&) {
    var at = 0;
    while at < queue.len {
        var link = db.rows[queue[at]].use; at++;
        while link >= 0 {
            let p = db.inputs[link]; link = p.next;
            if !db.rows[p.head].live && db.ready(p.head) { db.rows[p.head].live = true; queue.push(p.head); }
        }
    }
}
// Overdelete the affected closure, then seed only independent support. This
// avoids positive cycles keeping themselves true after a deletion.
fn change(db: Logic&, row: i32, delta: i32) {
    if row < 0 || row >= db.rows.len || db.rows[row].base + delta as i64 < 0 { abort("invalid evidence update"); }
    db.rows[row].base += delta;
    if db.rows[row].base > 0 && db.rows[row].live { return; }
    var queue: i32[>..] = [];
    if db.rows[row].base > 0 { db.rows[row].live = true; queue.push(row); db.propagate(queue); return; }
    var affected: i32[>..] = []; affected.push(row); db.rows[row].dirty = true;
    var at = 0;
    while at < affected.len {
        let id = affected[at]; at++; db.rows[id].live = false;
        var link = db.rows[id].use;
        while link >= 0 {
            let p = db.inputs[link]; link = p.next;
            if !db.rows[p.head].dirty { db.rows[p.head].dirty = true; affected.push(p.head); }
        }
    }
    for id in affected {
        db.rows[id].dirty = false;
        if db.ready(id) { db.rows[id].live = true; queue.push(id); }
    }
    db.propagate(queue);
}
recursive fn count_ways(db: Logic&, row: i32, memo: i64[:], depth: i64) -> i64 {
    if !db.rows[row].live { return 0; }
    if depth > 256 { return -1; }
    if memo[row] != 0 { return memo[row]; }
    memo[row] = -1; var n = db.rows[row].base as i64; var i = db.rows[row].proof;
    while i >= 0 {
        let t = db.terms[i]; i = t.next; var ways = 1; var unknown = false;
        var live = true;
        for j in db.clauses[t.rule].size as i64 { if !db.rows[db.inputs[t.first + j].row].live { live = false; break; } }
        if !live { continue; }
        for j in db.clauses[t.rule].size as i64 {
            let w = db.count_ways(db.inputs[t.first + j].row, memo, depth + 1);
            if w == 0 { ways = 0; break; }
            if w < 0 || ways > 9223372036854775807 / w { unknown = true; } else { ways *= w; }
        }
        if (ways > 0 && unknown) || n > 9223372036854775807 - ways { return -1; }
        n += ways;
    }
    memo[row] = n; return n;
}
fn ways(db: Logic&, row: i32) -> i64 {
    var memo: i64[>..] = []; memo.resize(db.rows.len, 0); return db.count_ways(row, memo, 0);
}

struct RouteCost { cost: i64 = -1, term: i32 = -1 }
// Min-plus evaluation over the same grounded hypergraph. Each premise is
// charged once per occurrence; a zero-cost cycle cannot bootstrap a plan.
fn cheapest(db: Logic&, costs: i64[:]) -> RouteCost[>..] {
    var best: RouteCost[>..] = []; best.resize(db.rows.len, RouteCost {});
    for t, i in db.rows {
        if t.base > 0 && i < costs.len && costs[i] >= 0 { best[i].cost = costs[i]; }
    }
    var work = 0;
    loop {
        var changed = false;
        for term, i in db.terms {
            work++; if work > 50000000 { abort("planning budget"); }
            var sum = 0;
            for k in db.clauses[term.rule].size as i64 {
                let c = best[db.inputs[term.first + k].row].cost;
                if c < 0 || sum > 9223372036854775807 - c { sum = -1; break; }
                sum += c;
            }
            if sum >= 0 && (best[term.head].cost < 0 || sum < best[term.head].cost) {
                best[term.head] = RouteCost { sum, i as i32 }; changed = true;
            }
        }
        if !changed { break; }
    }
    return best;
}

// Explicit negative evidence is independent, not negation by absence.
fn verdict(db: Logic&, predicate: u8[:], subject: u8[:], object: u8[:]) -> const u8[:] {
    let yes = db.lookup(predicate, subject, object); let no = db.lookup(str("!", predicate), subject, object);
    let supports = yes >= 0 && db.rows[yes].live; let rejects = no >= 0 && db.rows[no].live;
    if supports && rejects { return "conflicting"; }
    if supports { return "supported"; }
    if rejects { return "refuted"; }
    return "unknown";
}
