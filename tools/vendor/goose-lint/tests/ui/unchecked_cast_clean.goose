type Byte = u8;
fn narrow(n: u64) -> Byte {
    if n <= 255 { return n as Byte; }
    return 0;
}
fn generic_narrow<T>(items: T[:], n: u64) -> Byte {
    if items.len > 0 && n <= 255 { return n as Byte; }
    return 0;
}
fn main() {
    let signed:   i32 = -7;
    let unsigned: u32 = 7;
    let a = signed as u32;
    let b = unsigned as i32;
    {
        let inner: i32 = -7;
        let c = inner as i64;
        print(c);
    }
    let text = "as! u8";
    let raw = """
        n as! u8
        """;
    // n as! u8
    /* outer /* n as! u8 */ still comment */
    print(a, " ", b, " ", narrow(7), " ", generic_narrow([1, 2], 8), " ", text, " ", raw);
}
