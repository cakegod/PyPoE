fn main() {
    let xs = [1, 2, 3];
    let i = 2;
    print(xs[0], " ", xs[xs.len - 1], " ", xs[i - 1], " ", xs[-0], " ", xs[-1 + 1]);
    print(xs[..^1], " ", xs[1..3], " ", xs[1..1], " ", xs[..]);
}
