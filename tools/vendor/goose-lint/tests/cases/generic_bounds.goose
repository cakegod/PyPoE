struct Box<T> { value: T }
fn bounded<T: Box<i64>>(items: T[:], xs: i64[:]) -> i64 {
    for i in items.len { print(i); }
    if xs.len > 0 { return xs[xs.len - 1]; }
    return 0;
}
fn main() {
    let xs = [4, 8];
    print(xs[xs.len - 1]);
}
