fn main() {
    let xs = [1, 2, 3];
    let n = 2;
    let offset = -2;
    print(xs[0], xs[xs.len - 1], xs[n - 1], xs[-0], xs[-1 + 1], xs[-offset]);
    // xs[-1]
    /* outer /* xs[-1] */ still comment */
    let text = "xs[-1]";
    let raw = """
        xs[-1]
        """;
    print(text, raw);
}
