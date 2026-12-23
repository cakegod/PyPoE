struct Box { value: i64 }
var global = 5;
fn same(n: i64) -> i64 { return n; }
fn main() {
    var x = 1;
    var y = 2;
    x = y;
    x = x + 1;
    x += x;
    x = same(x);
    var box = Box { value: 3 };
    box.value = box.value;
    var xs = [1, 2, 3];
    xs[0] = xs[0];
    global = global;
    // x = x
    /* outer /* x = x */ still comment */
    let text = "x = x";
    let raw = """
        x = x
        """;
    print(x, " ", box.value, " ", xs, " ", global, " ", text, " ", raw);
}
