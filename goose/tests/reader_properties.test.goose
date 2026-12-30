import fixtures_dat from "./fixtures_dat";
import std;
import binary;
import dictionary;
import os;
import storage from "../storage";
import game from "../game";
import testing;
import process;
import .reader_properties_helpers;

fn reader_properties(t: Test&) {
    var random = rng { 202606 };
    lists(t, random);
    let tails = [0, 1, 17, 255];
    for i in 100 {
        let root = t.temp_dir("", Scratch.Fresh);
        indexes(t, root, i, random);
        var data: u8[>..] = [];
        for j in 256 * (1 + i % 8) + tails[(i / 8) % 4] { data.push(rand_u64(random) as! u8); }
        var raw = str("prefix");
        bundle(raw, data);
        raw.append("following");
        t.fixture("container", raw, Scratch.At { root });
        duplicate(t, root, data, if i % 2 == 0 { 2 } else { 4 });
        spans(t, root, data, i);
        archive(t, root, data, i);
    }
    let cache_base = t.temp_dir("", Scratch.Fresh);
    var bytes: u8[>..] = [];
    for i in 24 { bytes.push_n(i as u8, 256); }
    var raw: u8[>..] = [];
    bundle(raw, bytes);
    t.fixture("cache/Bundles2/test.bundle.bin", raw, Scratch.At { cache_base });
    reread(t, str(cache_base, "/cache"));
}

fn overlapping_bundle_reads(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    let name = "test.bundle.bin";
    for tail in [8, 10, 256] {
        var payload: u8[>..] = [];
        payload.push_n('a', 256);
        payload.push_n('b', 256);
        if tail != 256 { payload.push_n('c', tail); }
        var raw: u8[>..] = [];
        bundle(raw, payload);
        let file = t.fixture("Bundles2/test.bundle.bin", raw, Scratch.At { root });
        var cache = storage::BlockCache { root };
        var index = storage::Index { cache };
        var out: u8[>..] = [];
        if tail != 256 {
            let cross = storage::Entry { 0, 510, 5, true };
            t.check(storage::bundle_span(root, name, cross, out, index));
            t.equal(out, "bbccc");
            t.equal(cache.blocks[0].start, 256);
            t.equal(cache.blocks[0].size, 256);
            t.equal(cache.blocks[1].start, 512);
            t.equal(cache.blocks[1].size, tail);
            t.equal(cache.blocks[2].bundle, -1);
            let again = storage::Entry { 0, 512, 3, true };
            t.check(storage::bundle_span(root, name, again, out, index));
            t.equal(out, "bbcccccc");
            let empty = storage::Entry { 0, payload.len, 0, true };
            t.check(storage::bundle_span(root, name, empty, out, index));
            let past = storage::Entry { 0, payload.len - 1, 2, true };
            t.check(!(storage::bundle_span(root, name, past, out, index)));
            t.equal(out, "bbcccccc");
            // Make a second decode of either cached chunk fail, preserving lengths.
            raw[72 + 258] = 0;
            raw[72 + 516] = 0;
            t.fixture("Bundles2/test.bundle.bin", raw, Scratch.At { root });
            out.clear();
        }
        let full = storage::Entry { 0, 0, payload.len, true };
        t.check(storage::bundle_span(root, name, full, out, index));
        t.equal(out, payload);
        if tail == 256 {
            t.equal(cache.blocks[0].size, 256);
            t.equal(cache.blocks[1].size, 256);
        } else {
            t.equal(cache.blocks[2].start, 0);
            t.equal(cache.blocks[3].bundle, -1);
        }
        t.fixture("Bundles2/test.bundle.bin", raw[..raw.len - 1], Scratch.At { root });
        var bad = storage::Bundle {};
        t.check(!(storage::open_bundle(file, storage::Region { 0, raw.len - 1 }, bad)));
    }
}
