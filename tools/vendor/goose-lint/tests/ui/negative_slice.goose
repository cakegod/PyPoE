fn main() {
    let xs = [1, 2, 3];
    print(xs[-1..]);
    print(xs[..-1]);
    print(xs[-2..-1]);
    print(xs[..-0x1]);
    print(xs[..-9223372036854775808]);
}
