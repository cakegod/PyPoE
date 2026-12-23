fn main() {
    let items = [1, 2];
    {
        if items.len > 0 {
            for i in 0..items.len { print(items[i]); } // goose-lint: expect counted-loop -- intentional
        }
    }
    let text = "// goose-lint: expect counted-loop";
    let raw = """
        // goose-lint: expect counted-loop
        """;
    /* // goose-lint: expect counted-loop */ // block comment is not a directive
    print(text, raw);
}
