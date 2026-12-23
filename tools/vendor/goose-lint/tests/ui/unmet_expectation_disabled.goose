fn main() {
    let n = 300;
    let b = n as! u8; // goose-lint: expect unchecked-cast -- allowed exception
    print(b);
}
