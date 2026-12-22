import storage from "../storage";
import binary;
import os;

fn cached_slices() {
    var cache = storage::BlockCache {};
    var out: u8[>..] = [];
    fn chunk(bundle: i64, pos: i64, text: u8[:]) {
        var packed: u8[>..] = [0x4c, 6];
        packed.append(text);
        if !cache.cache_chunk(bundle, pos, packed, text.len) { abort("raw block"); }
    }
    chunk(3, 10, "abcdef");
    if !cache.copy_span(3, 12, 3, out) || out != "cde" { abort("cached span"); }
    if cache.copy_span(4, 12, 3, out) || cache.copy_span(3, 9, 2, out)
        || cache.copy_span(3, 14, 3, out) || cache.copy_span(3, 11, -1, out)
        || cache.copy_span(3, 0x7fffffffffffffff, 2, out) || out != "cde" { abort("invalid cached span"); }
    for i in 1..8 { chunk(3, 10 + i * 6, "uvwxyz"); }
    if !cache.copy_span(3, 10, 1, out) { abort("first block"); }
    chunk(4, 0, "last");
    if cache.copy_span(3, 16, 1, out) || !cache.copy_span(3, 15, 1, out)
        || !cache.copy_span(4, 0, 4, out) || out != "cdeaflast" { abort("LRU eviction"); }
    if cache.cache_chunk(5, 0, "x", 262145) || cache.cache_chunk(5, 0, "x", 7) || cache.copy_span(5, 0, 1, out) {
        abort("invalid block entered the cache");
    }
}

fn directory_paths() {
    var raw: u8[>..] = [];
    fn entry(code: u32, text: u8[:]) {
        binary::write_u32le(raw, code);
        if code != 0 { raw.append(text); raw.push(0); }
    }
    entry(0, "");
    entry(1, "data/");
    entry(1, "balance/");
    entry(0, "");
    entry(2, "alpha.datc64");
    entry(2, "beta.dat64");
    var listing = storage::DirectoryScan { 2 };
    if !listing.collect_directory(raw) || listing.paths.len != 2 || listing.paths[0] != "data/balance/alpha.datc64" || listing.paths[1] != "data/balance/beta.dat64" { abort("nested index prefixes"); }
    raw.pop_n(1);
    if listing.collect_directory(raw) { abort("unterminated index prefix"); }
    raw.clear();
    entry(1, "metadata/items/armour/body.it");
    entry(1, "metadata/items/armour/ignore.dds");
    if !listing.collect_directory(raw) || listing.paths[listing.paths.len - 1] != "metadata/items/armour/body.it" { abort("item directory filtering"); }
}

fn main() {
    directory_paths();
    cached_slices();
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
