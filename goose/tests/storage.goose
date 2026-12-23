import storage from "../storage";
import binary;
import os;
import testing from "../../tools/vendor/goose-test/testing";

fn put_chunk<T>(t: T&, cache: storage::BlockCache&, bundle: i64, pos: i64, text: u8[:]) {
    var packed: u8[>..] = [0x4c, 6];
    packed.append(text);
    t.truth(cache.cache_chunk(bundle, pos, packed, text.len));
}

fn cached_slices<T>(t: T&) {
    var cache = storage::BlockCache {};
    var out: u8[>..] = [];
    put_chunk(t, cache, 3, 10, "abcdef");
    t.truth(cache.copy_span(3, 12, 3, out));
    t.equal(out, "cde");
    t.truth(!cache.copy_span(4, 12, 3, out));
    t.truth(!cache.copy_span(3, 9, 2, out));
    t.truth(!cache.copy_span(3, 14, 3, out));
    t.truth(!cache.copy_span(3, 11, -1, out));
    t.truth(!cache.copy_span(3, 0x7fffffffffffffff, 2, out));
    t.equal(out, "cde");
    for i in 1..8 { put_chunk(t, cache, 3, 10 + i * 6, "uvwxyz"); }
    t.truth(cache.copy_span(3, 10, 1, out));
    put_chunk(t, cache, 4, 0, "last");
    t.truth(!cache.copy_span(3, 16, 1, out));
    t.truth(cache.copy_span(3, 15, 1, out));
    t.truth(cache.copy_span(4, 0, 4, out));
    t.equal(out, "cdeaflast");
    t.truth(!cache.cache_chunk(5, 0, "x", 262145));
    t.truth(!cache.cache_chunk(5, 0, "x", 7));
    t.truth(!cache.copy_span(5, 0, 1, out));
}

fn directory_paths<T>(t: T&) {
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
    t.truth(listing.collect_directory(raw));
    t.equal(listing.paths.len, 2);
    t.equal(listing.paths[0], "data/balance/alpha.datc64");
    t.equal(listing.paths[1], "data/balance/beta.dat64");
    raw.pop_n(1);
    t.truth(!listing.collect_directory(raw));
    raw.clear();
    entry(1, "metadata/items/armour/body.it");
    entry(1, "metadata/items/armour/ignore.dds");
    t.truth(listing.collect_directory(raw));
    t.equal(listing.paths[listing.paths.len - 1], "metadata/items/armour/body.it");
}

fn test_cached_slices(t: Test&) { cached_slices(t); }
fn test_directory_paths(t: Test&) { directory_paths(t); }

fn test_storage_formats(t: Test&) {
    var result: u8[>..] = [];
    t.truth(storage::extract("tests/fixtures/minimal_data", "Data/ItemClasses.datc64", result));
    t.equal(result.len, 22081);
    let encoded: u8[] = [11, 2, 128, 104, 101, 108, 108, 111, 3];
    var plain: u8[>..] = [];
    t.truth(storage::brotli(encoded, 5, plain));
    t.equal(plain, "hello");
    var chunk: u8[>..] = [];
    let packed: u8[] = [0x4c, 6, 'a', 'b', 'c'];
    t.truth(storage::unpack(packed, 3, chunk));
    t.equal(chunk, "abc");
    t.truth(!storage::unpack(packed, 0x7fffffff, chunk));
    t.equal(storage::key("Data/ItemClasses.datc64", 0x07e47507b4a92e53), 0xa6871c8ffa4a0449);
    t.truth(!storage::safe("../bad"));
    t.truth(!storage::safe("/bad"));
    t.truth(!storage::safe("a/../b"));
}
