struct Sink { calls: i64 }
fn append(s: Sink&, text: u8[:]) { s.calls++; }
fn copy_into(a: i64, b: i64) { print(a + b); }
fn main() {
    var sink = Sink { 0 };
    sink.append("");
    copy_into(1, 2);
    print(sink.calls);
}
