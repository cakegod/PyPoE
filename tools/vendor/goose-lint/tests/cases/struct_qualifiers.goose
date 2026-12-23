struct Hdr { magic: u8[4], pad, size: u32, let kind: u8, const name: u8[..8], pad 4, tail: u8 }
fn main() {
    var h = Hdr { magic: "GOOS", size: 4, kind: 1, name: "x", tail: 2 };
    h.size = 8;
    print(h, " ", h.name.cap, " ", h.tail);
}
