fn main() {
    let xs = [1, 2, 3];
    let a = 1;
    let b = 3;
    print(xs[1..1], xs[1..3], xs[3..3], xs[..3], xs[3..], xs[..]);
    print(xs[a..b], xs[1 + 0..3]);
    // xs[3..1]
    /* outer /* xs[3..1] */ still comment */
    let text = "xs[3..1]";
    let raw = """
        xs[3..1]
        """;
    print(text, raw);
}
