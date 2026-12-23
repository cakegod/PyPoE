struct Shelf { slots: i64 }
fn len(s: Shelf) -> i64 { return s.slots; }
type Grid = i64[2][2];
fn last<T>(xs: T[:]) -> T {
    if xs.len > 0 { return xs[xs.len - 1]; }
    return xs[0];
}
fn first(xs: Grid) -> i64 { return xs[0][0]; }
fn main() {
    var xs = [1, 2, 3];
    let labels = ["a", "b"];
    for i in xs.len { if i > 0 { print(xs[i - 1]); } }
    print(xs[..xs.len].len);
    print(xs[(xs.len - 1)]);
    print(labels[labels.len - 1]);
    let shelves = [Shelf { slots: 1 }, Shelf { slots: 2 }];
    print(shelves[shelves.len - 1].slots);
    let other = [4, 5, 6];
    print(other[xs.len - 1]);
    let shelf = Shelf { slots: 2 };
    print(xs[shelf.len() - 1]);
    let signed:   i64 = -1;
    let unsigned: u64 = 3;
    print(xs[unsigned as i64 - 1] + signed);
    let grid: Grid = [[1, 2], [3, 4]];
    print(first(grid), " ", last(xs));
    let empty: i64[0] = [];
    print(empty.len);
    // xs[xs.len]
    let text = "xs[xs.len]";
    let raw = """
        xs[xs.len]
        """;
    /* outer /* xs[xs.len] */ still comment */
    print(text, raw);
    {
        let xs = [9];
        if xs.len > 0 { print(xs[xs.len - 1]); }
    }
    if xs.len > 0 { print(xs[0]); }
}
