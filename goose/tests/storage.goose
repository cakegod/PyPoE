import storage from "../storage";
import binary;
import os;

fn main() {
    var result: u8[>..] = [];
    if !storage::extract("tests/fixtures/minimal_data", "Data/ItemClasses.datc64", result) || result.len != 22081 { abort("loose table"); }
    let encoded: u8[] = [11, 2, 128, 104, 101, 108, 108, 111, 3];
    var plain: u8[>..] = [];
    if !storage::brotli(encoded, 5, plain) || plain != "hello" { abort("Brotli"); }
    var chunk: u8[>..] = [];
    let packed: u8[] = [0x4c, 6, 'a', 'b', 'c'];
    if !storage::unpack(packed, 3, chunk) || chunk != "abc" { abort("raw Kraken"); }
    if storage::unpack(packed, 0x7fffffff, chunk) { abort("unbounded chunk"); }
    if storage::key("Data/ItemClasses.datc64", 0x07e47507b4a92e53) != 0xa6871c8ffa4a0449 { abort("legacy path"); }
    if storage::safe("../bad") || storage::safe("/bad") || storage::safe("a/../b") { abort("bundle traversal"); }
    if arg_count() == 3 {
        let argv = args();
        var data: u8[>..] = [];
        if !storage::extract(argv[1], argv[2], data) { abort("missing game file"); }
        write_stdout(data);
    }
}
