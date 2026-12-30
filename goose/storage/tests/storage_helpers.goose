import storage from "..";
import fixtures_dat from "../../tests/fixtures_dat";
import binary;
import os;
import testing;

fn put_chunk<T>(t: T&, cache: storage::BlockCache&, bundle: i64, pos: i64, text: u8[:]) {
    var packed: u8[>..] = [0x4c, 6];
    packed.append(text);
    t.check(cache.cache_chunk(bundle, pos, packed, text.len));
}

fn cached_slices<T>(t: T&) {
    var cache = storage::BlockCache {};
    var out: u8[>..] = [];
    put_chunk(t, cache, 3, 10, "abcdef");
    t.check(cache.copy_span(3, 12, 3, out));
    t.equal(out, "cde");
    t.check(!cache.copy_span(4, 12, 3, out));
    t.check(!cache.copy_span(3, 9, 2, out));
    t.check(!cache.copy_span(3, 14, 3, out));
    t.check(!cache.copy_span(3, 11, -1, out));
    t.check(!cache.copy_span(3, 0x7fffffffffffffff, 2, out));
    t.equal(out, "cde");
    for i in 1..8 { put_chunk(t, cache, 3, 10 + i * 6, "uvwxyz"); }
    t.check(cache.copy_span(3, 10, 1, out));
    put_chunk(t, cache, 4, 0, "last");
    t.check(!cache.copy_span(3, 16, 1, out));
    t.check(cache.copy_span(3, 15, 1, out));
    t.check(cache.copy_span(4, 0, 4, out));
    t.equal(out, "cdeaflast");
    t.check(!cache.cache_chunk(5, 0, "x", 262145));
    t.check(!cache.cache_chunk(5, 0, "x", 7));
    t.check(!cache.copy_span(5, 0, 1, out));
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
    t.check(listing.collect_directory(raw));
    t.equal(listing.paths.len, 2);
    t.equal(listing.paths[0], "data/balance/alpha.datc64");
    t.equal(listing.paths[1], "data/balance/beta.dat64");
    raw.pop_n(1);
    t.check(!listing.collect_directory(raw));
    raw.clear();
    entry(1, "metadata/items/armour/body.it");
    entry(1, "metadata/items/armour/ignore.dds");
    t.check(listing.collect_directory(raw));
    t.equal(listing.paths[listing.paths.len - 1], "metadata/items/armour/body.it");
    // Filtering is a retention choice, not a way to bypass validation.
    var tables = storage::DirectoryScan { game_id: 2, tables_only: true };
    t.check(tables.collect_directory(raw));
    t.equal(tables.paths.len, 0);
    t.equal(tables.matched, 1);
    raw.clear();
    entry(1, "metadata/items/bad/../name.it");
    t.check(!tables.collect_directory(raw));
    raw.clear();
    entry(1, "metadata/items/item.it");
    tables.matched = 1048576;
    t.check(!tables.collect_directory(raw));
    tables.matched = 0;
    tables.bytes = 134217728;
    t.check(!tables.collect_directory(raw));
}
