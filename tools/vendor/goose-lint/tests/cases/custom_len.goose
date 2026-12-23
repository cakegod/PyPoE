struct Counter { calls: i64 }
fn len(c: Counter) -> i64 { return c.calls; }
fn main() {
    let xs = [1, 2];
    let counter = Counter { calls: 2 };
    var total = 0;
    for i in 0..counter.len() { total += xs[i]; }
    print(total, " ", xs[counter.len() - 1]);
}
