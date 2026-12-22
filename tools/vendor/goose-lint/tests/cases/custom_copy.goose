fn copy(x: u8[:]) -> u8[>..] { return str("longer"); }
fn main() { let a = str("hi"); print(copy(a).len); print(a.len); }
