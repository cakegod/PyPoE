namespace profiling;
import game from "../game";
import dictionary;
import math;
import std;

// Compare scalar values by content, not payload address or the unused second
// word of an external reference. For lists the feature is length, not content.
fn categories(t: game::Table&, c: game::Column) -> i32[>..] {
    var result: i32[>..] = []; result.resize(t.count, -1);
    var keys = dictionary<const u8[:], i32> {};
    var lengths = dictionary<i64, i32> {};
    for row in t.count {
        let values, ok = t.values(row, c);
        if !ok { continue; }
        if c.many {
            lengths.update(values.count, lengths.count as i32) { id => result[row] = id; };
        } else if c.kind == game::Kind.Text {
            let offset = values.integer(0);
            if offset < 8 || offset > t.data.len - t.base - 4 { continue; }
            var end = t.base + offset;
            let text, valid = game::utf16(t.data, end, true);
            if valid { keys.update(t.data[t.base + offset..end], keys.count as i32) { id => result[row] = id; }; }
        } else if !values.missing(0) {
            let width = if c.kind == game::Kind.Ref { t.word } else { values.size };
            keys.update(values.data[..width], keys.count as i32) { id => result[row] = id; };
        }
    }
    return result;
}

struct Violation { first: i64 = -1, second: i64 = -1 }
struct Association {
    rows:    i64       = 0, left: i64 = 0, right: i64 = 0, pairs: i64 = 0,
    bits:    f64       = 0, gain: f64 = 0, entropy: f64 = 0,
    forward: Violation = Violation {}, reverse: Violation = Violation {},
}
fn information_costs(rows: i64) -> f64[>..] {
    var costs: f64[>..] = []; costs.push(0.0);
    for n in 1..rows + 1 { costs.push(n * log2(n as f64)); }
    return costs;
}
struct Bin { first: i32 = -1, count: i32 = 0 }
fn association(x: i32[:], y: i32[:], costs: f64[:]) -> Association {
    var a = Association {};
    var left: Bin[>..] = []; var right: Bin[>..] = [];
    left.resize(x.len, Bin {}); right.resize(y.len, Bin {});
    var joint = dictionary<u64, i32> {};
    var total = 0.0; var lx = 0.0; var ly = 0.0;
    fn add(b: Bin&, n: i64&, v: Violation&, other: i32[:], row: i64) -> f64 {
        if b.count == 0 { b.first = row as i32; n++; }
        else if v.first < 0 && other[b.first] != other[row] { v = Violation { b.first, row }; }
        b.count++; return costs[b.count] - costs[b.count - 1];
    }
    for key, row in x {
        let other = y[row]; if key < 0 || other < 0 { continue; }
        a.rows++;
        lx += add(left[key], a.left, a.forward, y, row);
        ly += add(right[other], a.right, a.reverse, x, row);
        joint.update(((key as u64) << 32) | (other as u64), 0) { count =>
            count++; total += costs[count] - costs[count - 1];
        };
    }
    a.pairs = joint.count;
    if a.rows == 0 { return a; }
    let n = a.rows as f64;
    a.entropy = (costs[a.rows] - ly) / n;
    a.bits = max(0.0, (costs[a.rows] + total - lx - ly) / n);
    // BIC difference in bits: penalize memorizing near-unique categories.
    a.gain = n * a.bits - 0.5 * (a.left - 1) * (a.right - 1) * log2(n);
    return a;
}
