fn f<T: Foo<Bar>>() {
    let xs = [1, 2];
    for i in 0..xs.len { print(xs[i]); }
    let n = 300;
    let b = n as! u8;
    print(xs[xs.len], b);
}
fn main() {}
