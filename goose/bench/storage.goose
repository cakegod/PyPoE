import storage from "../storage";
import os;
import std;
import binary;
fn main() {
    let argv = args();
    if argv.len < 3 { abort("expected game root and one or more table paths"); }
    var index: u8[>..] = [];
    let start = clock_ns();
    if !storage::index_data(argv[1], index) { abort("invalid bundle index"); }
    print("index: ", index.len, " bytes in ", (clock_ns() - start) / 1000, " us");
    if index.len > 0 {
        var pos = 4;
        let count = binary::u32le(index, 0);
        for i in count { pos += 8 + binary::u32le(index, pos); }
        print(count, " bundles; ", binary::u32le(index, pos), " file records; directory offset ", pos + 4 + 20 * binary::u32le(index, pos));
    }
    for path in argv[2..] {
        var data: u8[>..] = [];
        let before = clock_ns();
        if !storage::load(argv[1], path, index, data) { abort(path); }
        print(path, ": ", data.len, " bytes in ", (clock_ns() - before) / 1000, " us");
    }
}
