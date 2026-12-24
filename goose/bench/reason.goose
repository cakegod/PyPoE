// Offline analysis over kg facts; never feeds inferred rows to exporters.
import game from "../game";
import storage from "../storage";
import source from "../source";
import profiling from "../profiling";
import os;
import std;

fn input(path: u8[:]) -> u8[>..] {
    var data: u8[>..] = []; if !read_file(path, data) { abort(path); } return data;
}
struct Update { id: i32, delta: i32 }
fn inference(a: u8[:][:]) {
    let program = input(a[3]); var db = profiling::Logic {};
    if !db.program(program) { abort("invalid or unsafe rules"); }
    block { let text = input(a[2]); if !db.ingest(text) { abort("invalid triples"); } }
    var changes: Update[>..] = [];
    if a.len == 5 && a[1] == "infer" {
        let patch = input(a[4]);
        for line in split(patch, '\n') {
            if line.len == 0 { continue; }
            let f = split(line, '\t');
            if f.len != 4 || (f[0] != "+" && f[0] != "-") || f[1].len == 0 || f[3].len == 0 || contains(line, '\r') { abort("invalid signed triple"); }
            let p = db.predicates.get(f[2]); if !p { abort("unknown update predicate"); }
            let id = db.tuple(profiling::Triple { p, db.symbol(f[1]), db.symbol(f[3]) });
            changes.push(Update { id, if f[0] == "+" { 1 } else { -1 } });
        }
    }
    db.close_rules();
    var initial: bool[>..] = []; for row in db.rows { initial.push(row.live); }
    for u in changes { db.change(u.id, u.delta); }
    var costs: i64[>..] = [];
    if a[1] == "plan" {
        costs.resize(db.rows.len, -1); let file = input(a[4]);
        for line in split(file, '\n') {
            if line.len == 0 { continue; }
            let f = split(line, '\t'); if f.len != 4 { abort("expected cost and triple"); }
            let value, ok = parse_int(f[0]); let id = db.lookup(f[2], f[1], f[3]);
            if !ok || value < 0 || id < 0 || db.rows[id].base == 0 || costs[id] >= 0 { abort("invalid or duplicate base cost"); }
            costs[id] = value;
        }
    }
    var plans: profiling::RouteCost[>..] = [];
    if a[1] == "plan" { plans.append(db.cheapest(costs)); }
    var memo: i64[>..] = []; memo.resize(db.rows.len, 0);
    for row, i in db.rows {
        let k = row.key;
        print("tuple\t", i, "\t", db.symbols[k.a], "\t", db.symbols[k.p], "\t", db.symbols[k.b], "\t", row.base, "\t", initial[i], "\t", row.live, "\t", db.count_ways(i as i32, memo, 0));
        if plans.len > 0 && plans[i].cost >= 0 { print("plan\t", i, "\t", plans[i].cost, "\t", plans[i].term); }
    }
    for term, i in db.terms {
        var body = str("");
        for j in db.clauses[term.rule].size as i64 { format(body, "\t", db.inputs[term.first + j].row); }
        print("and\t", i, "\t", term.head, "\t", term.rule, body);
    }
    print("end\t", db.rows.len, "\t", db.terms.len);
}
fn main() {
    let a = args();
    if a.len == 4 && a[1] == "equal" {
        let result = profiling::equivalent(a[2], a[3]); if result < 0 { abort("invalid exact expression"); }
        print(if result == 1 { "equivalent" } else { "unproven" }); return;
    }
    if a.len == 3 && a[1] == "solve" { solve_file(a[2]); return; }
    if (a.len == 4 || a.len == 5) && (a[1] == "infer" || (a[1] == "plan" && a.len == 5)) { inference(a); return; }
    abort("equal LEFT RIGHT | solve CNF | infer FACTS RULES [SIGNED_UPDATES] | plan FACTS RULES COSTS");
}
fn solve_file(path: u8[:]) {
    let text = input(path); var conditions = profiling::Conditions {};
    if !conditions.read_conditions(text) { abort("invalid conditions"); }
    if conditions.solve() {
        print("satisfiable");
        for name, i in conditions.labels { print("assignment\t", name, "\t", conditions.assignment[i + 1]); }
    } else {
        conditions.minimize(); print("incompatible");
        for active, i in conditions.active { if active { print("core\t", i + 1, "\t", conditions.clauses[i]); } }
    }
}
