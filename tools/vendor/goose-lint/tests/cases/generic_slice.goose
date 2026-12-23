fn last<T>(xs: T[:]) -> T {
    if xs.len > 0 { return xs[xs.len - 1]; }
    return xs[0];
}
fn main() {
    let xs = [4, 8, 15, 16, 23];
    print(last(xs));
}
