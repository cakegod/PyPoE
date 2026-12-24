namespace knowledge;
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
        if db.symbols[k.p][0] == '!' {
            let predicate = db.symbols[k.p][1..];
            print("review\t", i, "\t", db.lookup(predicate, db.symbols[k.a], db.symbols[k.b]), "\t", db.verdict(predicate, db.symbols[k.a], db.symbols[k.b]));
        }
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
fn reason_command(a: u8[:][:]) {
    if (a.len == 5 && (a[1] == "community" || a[1] == "embed")) || (a.len == 7 && a[1] == "learn") { learning(a); return; }
    if a.len == 4 && a[1] == "equal" {
        let result = profiling::equivalent(a[2], a[3]); if result < 0 { abort("invalid exact expression"); }
        print(if result == 1 { "equivalent" } else { "unproven" }); return;
    }
    if a.len == 3 && a[1] == "solve" { solve_file(a[2]); return; }
    if (a.len == 4 || a.len == 5) && (a[1] == "infer" || (a[1] == "plan" && a.len == 5)) { inference(a); return; }
    abort("learn OLD NEW KIND FIELD TARGET | embed FACTS KIND FIELD | community FACTS KIND FIELD | equal LEFT RIGHT | solve CNF | infer FACTS RULES [SIGNED_UPDATES] | plan FACTS RULES COSTS");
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

struct Confusion { tp: i64 = 0, fp: i64 = 0, fn_count: i64 = 0, tn: i64 = 0 }
fn outcome(m: Confusion&, guess: bool, positive: bool) {
    if guess { if positive { m.tp++; } else { m.fp++; } }
    else if positive { m.fn_count++; } else { m.tn++; }
}
fn metrics(m: Confusion&, name: u8[:]) { print("held_out\t", name, "\t", m.tp, "\t", m.fp, "\t", m.fn_count, "\t", m.tn); }
fn learning(a: u8[:][:]) {
    var p = profiling::Panel {};
    if a[1] == "community" || a[1] == "embed" {
        block { let text = input(a[2]); if !p.sample(text, a[3], "", "", false, a[4]) { abort("invalid projection"); } }
        if a[1] == "embed" {
            let vectors = p.embed();
            for vector, i in vectors {
                var line = str("embedding\t", p.entities[i].key);
                for x in vector.x { format(line, "\t", x); } print(line);
            }
            print("end\t", vectors.len); return;
        }
        let groups = p.communities();
        for id, i in groups { print("group\t", id, "\t", p.entities[i].key); }
        print("end\t", p.entities.len, "\t", p.features.len, "\t", p.contacts.len); return;
    }
    block { let text = input(a[2]); if !p.sample(text, a[4], a[5], a[6], false) { abort("invalid training facts"); } }
    block { let text = input(a[3]); if !p.sample(text, a[4], a[5], a[6], true) { abort("invalid test facts"); } }
    let rule = p.learn(); let vectors = p.embed(); let model = p.fit(vectors);
    if rule.a >= 0 {
        print("candidate\t", a[5], "\t", a[6], "\t", rule.positive, "\t", rule.negative);
        print("requires\t", p.features[rule.a].name);
        if rule.a != rule.b { print("requires\t", p.features[rule.b].name); }
    } else { print("no_clause"); }
    var neural = Confusion {}; var baseline = Confusion {}; var clause = Confusion {};
    var pos = 0; var neg = 0;
    for item in p.entities { if !item.held && item.label == 1 { pos++; } else if !item.held && item.label == 0 { neg++; } }
    var evaluated = 0;
    for item, i in p.entities {
        if !item.held { continue; }
        let score = model.score(vectors[i]); let prediction = p.matches(rule, i as i32);
        print("prediction\t", item.key, "\t", score, "\t", prediction, "\t", item.label);
        if item.label < 0 { continue; }
        evaluated++; baseline.outcome(pos > neg, item.label == 1); neural.outcome(score >= 0.5, item.label == 1); clause.outcome(prediction, item.label == 1);
    }
    baseline.metrics("majority"); if rule.a >= 0 { clause.metrics("clause"); } neural.metrics("neural");
    print("end\t", pos, "\t", neg, "\t", evaluated);
}
