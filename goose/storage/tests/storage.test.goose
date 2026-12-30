import storage from "..";
import fixtures_dat from "../../tests/fixtures_dat";
import binary;
import os;
import testing;
import .storage_helpers;

fn cached_slices(t: Test&) { cached_slices(t); }
fn directory_paths(t: Test&) { directory_paths(t); }

fn storage_formats(t: Test&) {
    var result: u8[>..] = [];
    t.check(storage::extract("tests/fixtures/minimal_data", "Data/ItemClasses.datc64", result));
    t.equal(result.len, 22081);
    let encoded: u8[] = [11, 2, 128, 104, 101, 108, 108, 111, 3];
    var plain: u8[>..] = [];
    t.check(storage::brotli(encoded, 5, plain));
    t.equal(plain, "hello");
    var chunk: u8[>..] = [];
    let packed: u8[] = [0x4c, 6, 'a', 'b', 'c'];
    t.check(storage::unpack(packed, 3, chunk));
    t.equal(chunk, "abc");
    t.check(!storage::unpack(packed, 0x7fffffff, chunk));
    t.equal(storage::key("Data/ItemClasses.datc64", 0x07e47507b4a92e53), 0xa6871c8ffa4a0449);
    t.check(!storage::safe("../bad"));
    t.check(!storage::safe("/bad"));
    t.check(!storage::safe("a/../b"));
}

fn nested_directory_windows(t: Test&) {
    // Split codes, names and directories across inner and outer chunks.
    // Revisit old pages by describing directories out of physical order.
    var paths: u8[>..] = [];
    fn entry(code: u32, text: u8[:]) {
        binary::write_u32le(paths, code);
        if code != 0 { paths.append(text); paths.push(0); }
    }
    entry(0, ""); entry(1, "data/balance/"); entry(0, "");
    for i in 25 { entry(1, str("sample-", i, ".datc64")); }
    let table_bytes = paths.len;
    entry(0, ""); entry(1, "metadata/items/"); entry(0, "");
    for i in 32 { entry(1, str("item-", i, ".it")); }
    let item_bytes = paths.len - table_bytes;
    paths.push_n(0, 512); // unreferenced inner pages must still be decoded
    var packed: u8[>..] = [];
    bundle(packed, paths);
    var index: u8[>..] = [];
    put(index, 0); put(index, 0); put(index, 3);
    for n in 3 {
        binary::write_u64le(index, if n == 0 { 0x07e47507b4a92e53 } else { n as u64 });
        put(index, if n == 0 { table_bytes } else { 0 });
        put(index, if n == 0 { item_bytes } else { table_bytes });
        put(index, 0);
    }
    index.append(packed);
    index.push_n(0, 512); // unreferenced outer pages must still be decoded

    let root = t.temp_dir();
    // Exercise both the normal windowed path (small reordered index) and
    // repeated overlaps beyond its traversal budget. Corrupt unused pages
    // and invalid directory spans must be rejected in either selection mode.
    for n in 6 {
        let current = t.temp_dir(str(n), Scratch.At { root });
        var raw: u8[>..] = [];
        var bytes = str(index);
        var directory_size = 60;
        if n >= 4 {
            bytes.clear();
            put(bytes, 0); put(bytes, 0); put(bytes, 80);
            directory_size = 1600;
            for i in 80 {
                binary::write_u64le(bytes, if i == 0 { 0x07e47507b4a92e53 } else { i as u64 });
                put(bytes, if i % 2 == 0 { table_bytes } else { 0 });
                put(bytes, if i % 2 == 0 { item_bytes } else { table_bytes });
                put(bytes, 0);
            }
            bytes.append(packed);
        }
        if n == 1 || n == 5 {
            let pieces = binary::u32le(packed, 36);
            var offset = 12 + directory_size + 60 + 4 * (pieces as i64);
            for i in pieces - 1 { offset += binary::u32le(packed, 60 + 4 * i); }
            bytes[offset] = 0xff;
        }
        if n == 3 { // descriptor extends beyond the nested bundle
            for i in 12..16 { bytes[12 + i] = 0xff; }
        }
        bundle(raw, bytes);
        if n == 2 {
            let pieces = binary::u32le(raw, 36);
            var offset = 60 + 4 * (pieces as i64);
            for i in pieces - 1 { offset += binary::u32le(raw, 60 + 4 * i); }
            raw[offset] = 0xff;
        }
        t.fixture("Bundles2/_.index.bin", raw, Scratch.At { current });
        for only_tables in [false, true] {
            var idx = storage::Index {};
            var scan = storage::DirectoryScan { game_id: 2, tables_only: only_tables };
            let ok = storage::index_data(current, ["Data/B/known"], idx, -1, scan);
            t.equal(ok, n == 0 || n == 4);
            if !ok { continue; }
            let table_groups = if n == 0 { 2 } else { 40 };
            let item_groups = if n == 0 { 1 } else { 40 };
            t.equal(scan.paths.len, table_groups * 25 + (if only_tables { 0 } else { item_groups * 32 }));
            t.equal(scan.matched, table_groups * 25 + item_groups * 32);
            if only_tables {
                for i in table_groups * 25 {
                    t.equal(scan.paths[i], str("data/balance/sample-", i % 25, ".datc64"));
                }
            } else {
                for i in item_groups {
                    let at = i * 57;
                    for row in 32 { t.equal(scan.paths[at + row], str("metadata/items/item-", row, ".it")); }
                    for row in 25 { t.equal(scan.paths[at + 32 + row], str("data/balance/sample-", row, ".datc64")); }
                }
                if n == 0 {
                    for row in 25 { t.equal(scan.paths[57 + row], str("data/balance/sample-", row, ".datc64")); }
                }
            }
            let hit = idx.entries.get(storage::key("metadata/items/item-0.it", idx.seed));
            t.equal(!!hit, !only_tables);
        }
    }
}
