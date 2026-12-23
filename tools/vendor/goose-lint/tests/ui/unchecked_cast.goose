type Byte = u8;
fn narrow_alias(n: u64) -> Byte { return n as! Byte; }
fn narrow(n: i64) -> u8 { return n as! u8; }
fn widen(n: u8) -> i64 { let x = n as! i64; return x; }
fn main() {
    let signed:   i32 = -7;
    let unsigned: u32 = 7;
    let a = signed as! u32;
    let b = unsigned as! i32;
    let c = narrow(300);
    let d = narrow_alias(500);
    let e = widen(5);
    print(a, " ", b, " ", c, " ", d, " ", e);
}
