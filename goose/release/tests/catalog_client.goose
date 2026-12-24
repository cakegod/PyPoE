import std;
import os;
import binary;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";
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
    let root = t.make_fixture_dir(base, str(name, "/1.0.0.1"));
    t.dir_exists(root);
    t.write_fixture(root, "Bundles2/_.index.bin", single_table_index());
    if with_bundle {
        let raw = raw_dat();
        var packed: u8[>..] = [];
        bundle(packed, raw[..]);
        t.write_fixture(root, "Bundles2/test.bundle.bin", packed);
    }
    return root;
}

fn run_catalog<T>(t: T&, exe: u8[:], cache: u8[:], output: u8[:], base: u8[:], expected: i64) -> u8[>..], u8[>..] {
    var argv: (const u8[:])[>..] = [exe[..], "table", "catalog", "--data-dir", cache[..], "--output-dir", output[..], "--offline"];
    return t.expect(argv[..], ProcessOptions { cwd: base }, expected);
}

fn test_catalog_index_fixture(t: Test&) {
    t.equal(storage::key(TABLE, SEED), 0xa6871c8ffa4a0449);
    let raw = raw_dat();
    t.equal(raw.len, 12);
    let index = single_table_index();
    t.truth(index.len > 64);
    var packed: u8[>..] = [];
    bundle(packed, raw[..]);
    t.truth(packed.len > raw.len);
}

fn test_catalog_client(t: Test&) {
    let exe = t.repo_path(".cache/goose/pypoe");
    if !file_exists(exe) {
        t.skip("requires built .cache/goose/pypoe CLI (needs ICU/Brotli/OpenSSL headers absent in cloud)");
    }
    let base = t.sandbox();
    let cache = make_cache(t, base, "client", true);
    t.equal(storage::key(TABLE, SEED), 0xa6871c8ffa4a0449);
    let out = str(base, "/catalog");
    let stdout, stderr = run_catalog(t, exe, cache, out, base, 0);
    t.equal(stdout, "");
    t.contains(stderr, str("Saved 1 tables to ", out, "\n"));
    t.file_exists(str(out, "/tables.json"));
    t.file_exists(str(out, "/catalog.lua"));
    var names: u8[>..] = [];
    t.truth(list_dir(str(out, "/data"), names));
    t.equal(names.len, 64 + 5);
    let shard_name, _, _ = split_once(names, '\n');
    var shard: u8[>..] = [];
    t.truth(read_file(str(out, "/data/", shard_name), shard));
    // These are both physical foreign-key fields in the pinned ItemClasses layout.
    t.contains(shard, "[\"ItemClassCategory\"]={\"ItemClassCategories\",0,\"\"}");
    t.contains(shard, "[\"IdentifyAchievements\"]={\"AchievementItems\",0,\"\"}");
    var tables: u8[>..] = [];
    t.truth(read_file(str(out, "/tables.json"), tables));
    t.contains(tables[..], "\"ItemClasses\": {");
    t.contains(tables[..], "\"count\": 0");
    t.contains(tables[..], "\"status\": \"ready\"");
    t.contains(tables[..], "\"path\": \"Data/ItemClasses.datc64\"");
    t.contains(tables[..], "\"status\": \"absent\"");

    // Inventory obtains build, pinned index and actual producer layout in this same run.
    let worker_out = str(base, "/worker-catalog");
    var worker: (const u8[:])[>..] = [exe[..], "catalog-worker", cache[..], "1.0.0.1", worker_out[..]];
    let evidence, worker_err = t.expect(worker[..], ProcessOptions { cwd: base }, 0);
    // Independently calculated SHA-256 of the fixture index bytes.
    let digest = "6b31e1fbfc607d8b4e2d7472ce84e43846d8beb6038a4a0def5e6087e4e4f6e4";
    t.equal(evidence, str("1.0.0.1\t", digest[..], "\tbce45893fd50ecae7414ef38e1c4274587d217b0a53802da6776a69d439a806d\n"));
    t.equal(worker_err, "");
    var worker_tables: u8[>..] = [];
    t.truth(read_file(str(worker_out, "/tables.json"), worker_tables));
    t.equal(worker_tables, tables);

    // Repeating the build must fail before replacing an existing destination.
    var before: u8[>..] = [];
    t.truth(read_file(str(out, "/tables.json"), before));
    let _, duplicate_err = run_catalog(t, exe, cache, out, base, 1);
    t.contains(duplicate_err, str(out, " already exists. Choose a new destination."));
    var after: u8[>..] = [];
    t.truth(read_file(str(out, "/tables.json"), after));
    t.equal(after, before);

    // A missing indexed bundle publishes error status and exits nonzero.
    let broken = make_cache(t, base, "broken", false);
    let broken_out = str(base, "/broken-catalog");
    let _, broken_err = run_catalog(t, exe, broken, broken_out, base, 1);
    t.contains(broken_err, str("Saved 0 tables to ", broken_out, "\n"));
    t.contains(broken_err, str("Check ", broken_out, "/tables.json for unreadable or missing tables.\n"));
    var broken_tables: u8[>..] = [];
    t.truth(read_file(str(broken_out, "/tables.json"), broken_tables));
    t.contains(broken_tables[..], "\"status\": \"error\"");
    t.contains(broken_tables[..], "MissingBundleError: Bundle \\\"Bundles2/test.bundle.bin\\\" for \\\"Data/ItemClasses.datc64\\\" is missing");
}
