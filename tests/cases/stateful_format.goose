struct Number { v: i64 }
fn format(out: u8[>..]&, x: Number) { if out.len > 0 { out.append(","); } format(out, x.v); }
fn main() {
    var a = str("prefix"); var b = str("prefix");
    a.append(str(Number { 2 }));
    format(b, Number { 2 });
    print(a, " vs ", b);
}
