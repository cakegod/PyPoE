import std;
import os;
import binary;
import testing;
import process;
import storage from "../../storage";
import fixtures_dat from "../../tests/fixtures_dat";

const SEED:  u64         = 0x07e47507b4a92e53;
const TABLE: const u8[:] = "Data/ItemClasses.datc64";

fn put_u32(out: u8[>..]&, value: i64) { binary::write_u32le(out, value as u32); }

fn raw_dat() -> u8[>..] {
    var out: u8[>..] = [0, 0, 0, 0];
    for i in 8 { out.push(0xbb); }
    return out;
}

fn single_table_index() -> u8[>..] {
    let raw = raw_dat();
    let hash = storage::key(TABLE, SEED);
    var payload: u8[>..] = [];
    put_u32(payload, 1);          // one bundle
    put_u32(payload, 4); payload.append("test");
    put_u32(payload, raw.len);    // bundle size hint
    put_u32(payload, 1);          // one indexed file
    binary::write_u64le(payload, hash);
    put_u32(payload, 0);          // bundle 0
    put_u32(payload, 0);          // offset 0
    put_u32(payload, raw.len);    // size
    put_u32(payload, 1);          // one directory record
    binary::write_u64le(payload, SEED);
    put_u32(payload, 0);          // directory position
    put_u32(payload, 0);          // directory length (empty stream)
    put_u32(payload, 0);          // padding
    var nested: u8[>..] = [];
    var zero:   u8[1]   = [0];
    bundle(nested, zero[..]);
    payload.append(nested);
    var index: u8[>..] = [];
    bundle(index, payload[..]);
    return index;
}

fn make_cache(t, base: u8[:], name: u8[:], with_bundle: bool) -> u8[>..] {
    let root = t.temp_dir(str(name, "/1.0.0.1"), Scratch.At { base });
    t.check(is_dir(root));
    t.fixture("Bundles2/_.index.bin", single_table_index(), Scratch.At { root });
    if with_bundle {
        let raw = raw_dat();
        var packed: u8[>..] = [];
        bundle(packed, raw[..]);
        t.fixture("Bundles2/test.bundle.bin", packed, Scratch.At { root });
    }
    return root;
}

fn run_catalog<T>(t: T&, exe: u8[:], cache: u8[:], output: u8[:], base: u8[:], expected: i64) -> u8[>..], u8[>..] {
    var argv: (const u8[:])[>..] = [exe[..], "table", "catalog", "--data-dir", cache[..], "--output-dir", output[..], "--offline"];
    let _, expect_out, expect_err = t.command(argv[..], ProcessOptions { cwd: base }, Exit.Code { expected }); return expect_out, expect_err;
}
