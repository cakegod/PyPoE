fn format(out: u8[>..]&, x: i64) { if out.len > 0 { out.append(","); } out.append("n"); }
fn main() { var a: u8[>..] = []; a.append("x"); a.append(str(1)); print(a); format(a, 1); print(a); }
