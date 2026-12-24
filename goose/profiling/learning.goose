namespace profiling;
import .fact_index;
import dictionary;
import std;
import math;

// A projection onto typed neighbours. Duplicate occurrences do not multiply
// the training signal. Neither the source name nor literals become features.
struct EntitySample { key: const u8[:], held: bool, label: i32 = -1, first: i32 = -1, observed: const u8[:] = "" }
struct Contact { feature: i32, owner: i32, next: i32, previous: i32 }
struct Feature { name: const u8[:], head: i32 = -1, degree: i32 = 0 }
root struct Panel {
    bytes:  u8[>..]                      = [], entities: EntitySample[>..] = [], features: Feature[>..] = [], contacts: Contact[>..] = [],
    owners: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    keys:   dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {}, seen: dictionary<u64, bool> = dictionary<u64, bool> {},
}
fn keep(p: Panel&, key: u8[:]) -> const u8[:] { let i = p.bytes.len; p.bytes.append(key); return p.bytes[i..]; }
fn sample(p: Panel&, text: u8[:], kind: u8[:], relation: u8[:], target: u8[:], held: bool, only: u8[:] = "*") -> bool {
    let prefix = str(kind, ":"); let excluded, id, named = split_once(target, ':');
    if relation.len > 0 && (!named || id.len == 0 || excluded.len == 0) { return false; }
    var tail: const u8[:] = text;
    while tail.len > 0 {
        let line, rest, more = split_once(tail, '\n'); tail = rest;
        if line.len == 0 { continue; }
        let src, pair, ok = split_once(line, '\t'); let field, dst, valid = split_once(pair, '\t');
        if !ok || !valid || dst.len == 0 || field.len == 0 || contains(dst, '\t') || contains(line, '\r') { return false; }
        if !starts_with(src, prefix) { continue; }
        var owner = p.entities.len as i32;
        let old = p.owners.get(src);
        if old { owner = old; if p.entities[owner].held != held { continue; } }
        else {
            if owner >= 100000 { return false; }
            let key = p.keep(src); p.owners.insert(key, owner); p.entities.push(EntitySample { key, held });
        }
        let category, name, found = split_once(dst, ':');
        if field == relation {
            let item = &p.entities[owner];
            if !found || category != excluded || name.len == 0 || (item.observed.len > 0 && item.observed != dst) { item.label = -2; }
            else if item.label == -1 { item.observed = p.keep(dst); item.label = if dst == target { 1 } else { 0 }; }
            continue;
        }
        if !found || dst[0] == '=' || category == excluded || category == kind || (only != "*" && field != only) { continue; }
        var feature = p.features.len as i32; let prior = p.keys.get(pair);
        if prior { feature = prior; }
        else { let token = p.keep(pair); p.features.push(Feature { token }); p.keys.insert(token, feature); }
        if !p.seen.insert(pair_key(owner, feature), true) { continue; }
        let index = p.contacts.len as i32; if index >= 4000000 { return false; }
        p.contacts.push(Contact { feature, owner, p.entities[owner].first, p.features[feature].head });
        p.entities[owner].first = index; p.features[feature].head = index; p.features[feature].degree++;
    }
    return true;
}
fn each_feature<F>(p: Panel&, row: i64) {
    var edge = p.entities[row].first;
    while edge >= 0 { let c = p.contacts[edge]; F(c.feature); edge = c.next; }
}
// Alternate majority votes across the incidence graph. Retain the incumbent
// on ties, otherwise use the smallest ID. No dense clique projection.
fn communities(p: Panel&) -> i32[>..] {
    var groups:  i32[>..] = []; for item, i in p.entities { groups.push(i as i32); }
    var modes:   i32[>..] = []; modes.resize(p.features.len, -1);
    var counts:  i32[>..] = []; counts.resize(groups.len, 0);
    var touched: i32[>..] = [];
    fn vote(id: i32) { if counts[id] == 0 { touched.push(id); } counts[id]++; }
    fn best(current: i32) -> i32 {
        var winner = current;
        for id in touched {
            if winner < 0 || counts[id] > counts[winner] || (counts[id] == counts[winner] && winner != current && id < winner) { winner = id; }
        }
        for id in touched { counts[id] = 0; } touched.clear(); return winner;
    }
    for round in 32 {
        for f, i in p.features {
            var edge = f.head; while edge >= 0 { let c = p.contacts[edge]; vote(groups[c.owner]); edge = c.previous; }
            modes[i] = best(modes[i]);
        }
        var changed = false;
        for group, i in groups {
            p.each_feature(i) { feature => if p.features[feature].degree > 1 { vote(modes[feature]); } };
            let next = best(group); if next != group { changed = true; groups[i] = next; }
        }
        if !changed { break; }
    }
    return groups;
}

// One- and two-literal Horn clauses, learned from explicit alternative
// outcomes only. Score with Laplace smoothing, not observed precision alone.
struct Learned { a: i32 = -1, b: i32 = -1, positive: i64 = 0, negative: i64 = 0 }
fn learn(p: Panel&) -> Learned {
    var patterns: Learned[>..] = []; var keys = dictionary<u64, i64> {}; var work = 0;
    fn count(a: i32, b: i32, label: i32) {
        work++; if work > 8000000 || patterns.len >= 1000000 { abort("clause search budget"); }
        keys.update(pair_key(a, b), patterns.len) { index =>
            if index == patterns.len { patterns.push(Learned { a, b }); }
            if label == 1 { patterns[index].positive++; } else { patterns[index].negative++; }
        };
    }
    for row, i in p.entities {
        if row.held || row.label < 0 { continue; }
        p.each_feature(i) { a =>
            count(a, a, row.label);
            p.each_feature(i) { b => if a < b { count(a, b, row.label); } };
        };
    }
    var best = Learned {}; var high = 0.0;
    for rule in patterns {
        if rule.positive < 2 { continue; }
        let score = (1.0 + rule.positive) / (2 + rule.positive + rule.negative);
        if score > high || (score == high && best.a != best.b && rule.a == rule.b) { best = rule; high = score; }
    }
    return best;
}
fn matches(p: Panel&, rule: Learned, row: i32) -> bool {
    return rule.a >= 0 && p.seen.contains(pair_key(row, rule.a)) && p.seen.contains(pair_key(row, rule.b));
}

// Inductive one-hop message passing. Each typed neighbour sends a signed
// feature bucket. The trained nonlinear readout never sees the label edge.
struct Vector { x: f64[128] = [0.0; 128] }
fn embed(p: Panel&) -> Vector[>..] {
    var vectors: Vector[>..] = []; vectors.resize(p.entities.len, Vector {});
    for f in p.features {
        let h = fact_index::text_tag(f.name); let k = h % 128; let sign = if (h & 128) != 0 { 1.0 } else { -1.0 };
        var edge = f.head;
        while edge >= 0 { let c = p.contacts[edge]; vectors[c.owner].x[k] += sign; edge = c.previous; }
    }
    for row, i in vectors {
        var norm = 0.0; for v in row.x { norm += v * v; }
        if norm > 0.0 { let scale = 1.0 / sqrt(norm); for j in 128 { vectors[i].x[j] *= scale; } }
    }
    return vectors;
}
struct Net { w: Vector[8] = [Vector {}; 8], bias: f64[8] = [0.0; 8], readout: f64[8] = [0.0; 8], base: f64 = 0.0 }
fn forward(net: Net&, row: Vector&, hidden: f64[:]) -> f64 {
    var logit = net.base;
    for h in 8 {
        var z = net.bias[h]; for x, i in row.x { z += x * net.w[h].x[i]; }
        hidden[h] = tanh(z); logit += net.readout[h] * hidden[h];
    }
    return 1.0 / (1.0 + exp(-logit));
}
fn score(net: Net&, row: Vector&) -> f64 { var hidden: f64[8] = [0.0; 8]; return net.forward(row, hidden); }
fn fit(p: Panel&, vectors: Vector[:]) -> Net {
    var net = Net {}; var pos = 0; var neg = 0;
    for item in p.entities { if !item.held && item.label == 1 { pos++; } else if !item.held && item.label == 0 { neg++; } }
    if pos == 0 || neg == 0 { abort("need positive and negative training examples"); }
    for h in 8 {
        net.readout[h] = if h % 2 == 0 { 0.1 } else { -0.1 };
        for i in 128 { net.w[h].x[i] = ((hash_mix((128 * h + i) as u64) % 1000) - 500.0) / 2500.0; }
    }
    var hidden: f64[8] = [0.0; 8];
    for epoch in 32 {
        var delta = Net {};
        for item, i in p.entities {
            if item.held || item.label < 0 { continue; }
            let y = net.forward(vectors[i], hidden);
            let error = (item.label - y) * 0.5 / (if item.label == 1 { pos } else { neg }); delta.base += error;
            for h in 8 {
                delta.readout[h] += error * hidden[h];
                let gradient = error * net.readout[h] * (1.0 - hidden[h] * hidden[h]); delta.bias[h] += gradient;
                for x, j in vectors[i].x { delta.w[h].x[j] += gradient * x; }
            }
        }
        net.base += delta.base;
        for h in 8 { net.bias[h] += delta.bias[h]; net.readout[h] += delta.readout[h]; for j in 128 { net.w[h].x[j] += delta.w[h].x[j]; } }
    }
    return net;
}
