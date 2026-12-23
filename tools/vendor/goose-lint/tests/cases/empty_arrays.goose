fn main() {
    var xs: i64[>..] = [];
    if xs.len == 0 { print("empty "); }
    xs.push(5);
    print(xs[xs.len - 1]);
}
