fn main() {
    let xs = [1, 2];
    var total = 0;
    {
        let xs = [3, 4, 5];
        for i in xs.len { total += xs[i]; }
    }
    if xs.len > 0 {
        let xs = [9];
        print(xs[0], " ", total);
    }
    print(xs[xs.len - 1]);
}
