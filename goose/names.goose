import std;

extern fn fold_point(cp: i32, mode: i32, out: i32[:]) -> i64;

// Mode 0 preserves accents for exact export, 1 folds accents, 2 also removes separators.
fn folded(s: u8[:], mode: i32 = 0) -> u8[>..] {
    var out: u8[>..] = [];
    each_utf8(s) { cp =>
        var points: i32[64] = [0; 64];
        let count = fold_point(cp as i32, mode, points);
        if count < 0 { fail("Unicode normalization failed."); }
        for i in count { push_utf8(out, points[i]); }
    };
    return out;
}

struct Choice { name: const u8[:], target: i64, key: const u8[:] }
struct Hit { index: i64, rank: i64 }

fn digit(c: u8) -> bool { c >= '0' && c <= '9' }

// Compare digit runs without converting arbitrarily long numbers to integers.
fn natural(a: u8[:], b: u8[:]) -> i64 {
    var i = 0;
    var j = 0;
    while i < a.len && j < b.len {
        if digit(a[i]) && digit(b[j]) {
            while i < a.len && a[i] == '0' { i++; }
            while j < b.len && b[j] == '0' { j++; }
            let x = i;
            let y = j;
            while i < a.len && digit(a[i]) { i++; }
            while j < b.len && digit(b[j]) { j++; }
            let delta = (i - x) - (j - y);
            if delta != 0 { return delta; }
            let order = compare(a[x..i], b[y..j]);
            if order != 0 { return order; }
        } else {
            if digit(a[i]) { return -1; }
            if digit(b[j]) { return 1; }
            if a[i] != b[j] { return (a[i] as i64) - b[j]; }
            i++; j++;
        }
    }
    return (a.len - i) - (b.len - j);
}

fn search(choices: Choice[:], count: i64, query: u8[:]) -> Hit[>..] {
    let needle = folded(trim(query), 1);
    let plain = folded(trim(query), 2);
    let terms = words(needle);
    var ranks: i64[>..] = [];
    for i in count { ranks.push(3); }
    var direct = false;
    for group in 2 {
        let pool = if group == 0 { choices[..count] } else { choices[count..] };
        var candidates: Hit[>..] = [];
        var best = 4;
        for choice, i in pool {
            let text = folded(choice.name, 1);
            let key = folded(choice.name, 2);
            var kind = 4;
            if needle.len == 0 || text == needle { kind = 0; }
            else if find(text, needle) >= 0 { kind = 1; }
            else if plain.len > 0 && find(key, plain) >= 0 { kind = 2; }
            else if terms.len > 1 && (all(terms) { word => find(text, word) >= 0 }) { kind = 3; }
            if kind < best { best = kind; }
            if kind == 4 { continue; }
            let full = plain.len > 0 && plain == key;
            if group == 1 && direct && kind > 1 && !full { continue; }
            candidates.push(Hit { index: i, rank: if kind == 2 && full { -1 } else { kind } });
        }
        for hit in candidates {
            let kind = if hit.rank == -1 { 2 } else { hit.rank };
            if kind > max(best, 1) && !(best == 1 && hit.rank == -1) { continue; }
            let c = pool[hit.index];
            var rank = if kind == 0 || (hit.rank == -1 && best == 1) { 0 } else { 1 };
            if group == 0 { direct = true; }
            else { rank = if kind == 0 || (plain.len > 0 && folded(c.name, 2) == plain) { 0 } else { 2 }; }
            ranks[c.target] = min(ranks[c.target], rank);
        }
    }
    var hits: Hit[>..] = [];
    for rank, i in ranks { if rank < 3 { hits.push(Hit { index: i, rank: rank }); } }
    sort(hits) { a, b =>
        let x = choices[a.index];
        let y = choices[b.index];
        let order = natural(x.key, y.key);
        a.rank < b.rank || (a.rank == b.rank && (order < 0 || (order == 0 && compare(x.name, y.name) < 0)))
    };
    return hits;
}
