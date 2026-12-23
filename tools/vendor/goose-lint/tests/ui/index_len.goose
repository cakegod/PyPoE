type Numbers = i64[3];
fn last_bad(xs: u8[:]) -> u8 { return xs[xs.len]; }
fn generic_bad<T>(xs: T[:]) -> T { return xs[xs.len]; }
fn main() {
    let numbers: Numbers = [1, 2, 3];
    let bytes:   u8[2]   = [1, 2];
    let words = ["a", "b"];
    print(last_bad(bytes));
    print(generic_bad([1, 2]));
    print(numbers[numbers.len]);
    print(bytes[bytes.len]);
    print(words[words.len]);
    let empty: i64[0] = [];
    print(empty[empty.len]);
    let xs = [1, 2];
    { let xs = [3, 4, 5]; print(xs[xs.len]); }
    if xs.len > 0 { print(1 + xs[xs.len]); }
}
