fn main() {
    var out: i64[>..] = [];
    let count = 3;
    for i in count { out.push(i); }
    let bytes = "hi";
    for byte in bytes { out.push(byte); }
    print(out);
}
