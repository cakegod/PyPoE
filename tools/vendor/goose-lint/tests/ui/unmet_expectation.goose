fn main() {
    let items = [1, 2];
    for i in 0..items.len { print(items[i]); } // goose-lint: expect typo
    print(42); // goose-lint: expect counted-loop
    for i in 0..items.len { print(i); } // goose-lint: expect counted-loop -- intentional
    for i in 0..items.len { print(i); } // goose-lint: expect counted-loop
}
