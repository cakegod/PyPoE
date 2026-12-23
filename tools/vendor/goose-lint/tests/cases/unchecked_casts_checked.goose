type Byte = u8;
fn narrow(n: i64) -> Byte {
    if n >= 0 && n <= 255 { return n as Byte; }
    return 0;
}
fn main() {
    let signed:   i32 = 7;
    let unsigned: u32 = 7;
    let a = signed as u32;
    let b = unsigned as i32;
    let c = narrow(255);
    print(a, " ", b, " ", c);
}
