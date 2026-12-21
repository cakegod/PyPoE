import storage from "../storage";
import os;
import std;

fn main() {
    let argv = args();
    if argv.len < 3 { abort("expected game root and one or more table paths"); }
    var index = storage::Index {};
    let start = clock_ns();
    if !storage::index_data(argv[1], argv[2..], index) { abort("invalid bundle index"); }
    print("index: ", index.offsets.len, " bundles in ", (clock_ns() - start) / 1000, " us");
    for path in argv[2..] {
        var data: u8[>..] = [];
        let before = clock_ns();
        if !storage::load(argv[1], path, index, data) { abort(path); }
        print(path, ": ", data.len, " bytes in ", (clock_ns() - before) / 1000, " us");
    }
}
