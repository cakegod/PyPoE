struct Counter { calls: i64 }
fn len(c: Counter) -> i64 { return c.calls; }
type Row = i64[4];
fn each<T>(xs: T[:]) {
    for i in xs.len { print(i); }
}
fn main() {
    let items = [1, 2, 3];
    for i in items.len { print(items[i]); }
    for i in 1..items.len { print(items[i]); }
    for i in 0..items.len - 1 { print(items[i]); }
    let counter = Counter { calls: 2 };
    for i in 0..counter.len() { print(i); }
    let rows: Row = [1, 2, 3, 4];
    for i in rows.len { print(rows[i]); }
    var empty: i64[>..] = [];
    for i in empty.len { print(i); }
    let signed:   i64 = 2;
    let unsigned: u64 = 2;
    for i in 0..signed { print(i); }
    for i in 0..unsigned { print(i); }
    {
        let items = [9, 10];
        for i in 0..items.len - 1 { print(items[i]); }
    }
    let text = "for i in 0..items.len { }";
    let raw = """
        for i in 0..items.len { }
        """;
    // for i in 0..items.len { }
    /* nested /* for i in 0..items.len { } */ comment */
    print(text, raw);
}
