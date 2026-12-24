namespace profiling;
import std;

// Keep labels on the evaluation side. No names, checked counts, destination
// nodes, target bounds or per-source declarations enter predict().
struct Example {
    source: i64, column: i64, target: i64, local: bool,
    low:    i64, high: i64, distinct: i64, malformed: i64,
}
struct Prior { incoming: i64 = 0, reciprocal: bool = false }

fn train(count: i64, examples: Example[:], held: i64) -> Prior[>..] {
    var prior: Prior[>..] = [];
    prior.resize(count, Prior {});
    for x in examples {
        if x.target < 0 || x.source == held || x.local || x.distinct == 0 || x.malformed != 0 { continue; }
        prior[x.target].incoming++;
        if x.target == held { prior[x.source].reciprocal = true; }
    }
    return prior;
}

struct Candidate { id: i64 = -1, score: f64 = 0.0 }
struct Guess {
    // Sixth place detects a tie across the top-five cutoff.
    top: Candidate[6] = [Candidate {}; 6], candidates: i64 = 0, tightest: i64 = -1, accept: bool = false,
}

fn predict(rows: i64[:], prior: Prior[:], source: i64, local: bool, low: i64, high: i64, distinct: i64) -> Guess {
    var guess = Guess {};
    if distinct == 0 || low < 0 { return guess; }
    var smallest = 0;
    for size, id in rows {
        if size <= high || (source == id) != local { continue; }
        guess.candidates++;
        if smallest == 0 || size < smallest { smallest = size; guess.tightest = id; }
        else if size == smallest { guess.tightest = -1; }
        // Heuristic, not a probability. Bound the effect of correlated samples.
        let fit = (high + 1) as f64 / size;
        var score = (1 + prior[id].incoming) as f64;
        if prior[id].reciprocal { score *= 4.0; }
        for k in min(distinct, 8) { score *= fit; }
        var at = 0;
        while at < 6 && guess.top[at].score >= score { at++; }
        if at == 6 { continue; }
        var j = 5;
        while j > at { guess.top[j] = guess.top[j - 1]; j--; }
        guess.top[at] = Candidate { id, score };
    }
    guess.accept = guess.candidates == 1 || (guess.candidates > 1 && distinct >= 4 && guess.top[0].score >= 4.0 * guess.top[1].score);
    return guess;
}

// A tie spanning the cutoff gets no credit, regardless of catalog order.
fn hit(g: Guess&, target: i64, k: i64) -> bool {
    for i in min(k, g.candidates) {
        if g.top[i].id == target { return g.top[i].score > g.top[k].score; }
    }
    return false;
}

struct Metrics {
    skipped:  i64 = 0, tested: i64 = 0, baseline: i64 = 0, first: i64 = 0, five: i64 = 0,
    accepted: i64 = 0, wrong: i64 = 0,
}

fn record(m: Metrics&, x: Example, g: Guess&) {
    if x.distinct == 0 || x.malformed != 0 { m.skipped++; return; }
    m.tested++;
    if g.tightest == x.target { m.baseline++; }
    if g.hit(x.target, 1) { m.first++; }
    if g.hit(x.target, 5) { m.five++; }
    if g.accept {
        m.accepted++;
        if !g.hit(x.target, 1) { m.wrong++; }
    }
}
