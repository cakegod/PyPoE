import std;
import os;
import binary;
import testing;
import process;
import storage from "../../storage";
import fixtures_dat from "../../tests/fixtures_dat";
import .catalog_client_helpers;

fn catalog_index_fixture(t: Test&) {
    t.equal(storage::key(TABLE, SEED), 0xa6871c8ffa4a0449);
    let raw = raw_dat();
    t.equal(raw.len, 12);
    let index = single_table_index();
    t.check(index.len > 64);
    var packed: u8[>..] = [];
    bundle(packed, raw[..]);
    t.check(packed.len > raw.len);
}

fn catalog_client(t: Test&) {
    let exe = t.path(Base.Repo, ".cache/goose/pypoe");
    if !file_exists(exe) {
        t.omit(Omit.Skip, "requires built .cache/goose/pypoe CLI (needs ICU/Brotli/OpenSSL headers absent in cloud)");
    }
    let base = t.temp_dir("", Scratch.Fresh);
    let cache = make_cache(t, base, "client", true);
    t.equal(storage::key(TABLE, SEED), 0xa6871c8ffa4a0449);
    let out = str(base, "/catalog");
    let stdout, stderr = run_catalog(t, exe, cache, out, base, 0);
    t.equal(stdout, "");
    t.check(find(stderr, str("Saved 1 tables to ", out, "\n")) >= 0);
    t.check(file_exists(str(out, "/tables.json")));
    t.check(file_exists(str(out, "/catalog.lua")));
    var names: u8[>..] = [];
    t.check(list_dir(str(out, "/data"), names));
    t.equal(names.len, 64 + 5);
    let shard_name, _, _ = split_once(names, '\n');
    var shard: u8[>..] = [];
    t.check(read_file(str(out, "/data/", shard_name), shard));
    // These are both physical foreign-key fields in the pinned ItemClasses layout.
    t.check(find(shard, "[\"ItemClassCategory\"]={\"ItemClassCategories\",0,\"\"}") >= 0);
    t.check(find(shard, "[\"IdentifyAchievements\"]={\"AchievementItems\",0,\"\"}") >= 0);
    var tables: u8[>..] = [];
    t.check(read_file(str(out, "/tables.json"), tables));
    t.check(find(tables[..], "\"ItemClasses\": {") >= 0);
    t.check(find(tables[..], "\"count\": 0") >= 0);
    t.check(find(tables[..], "\"status\": \"ready\"") >= 0);
    t.check(find(tables[..], "\"path\": \"Data/ItemClasses.datc64\"") >= 0);
    t.check(find(tables[..], "\"status\": \"absent\"") >= 0);

    // Inventory obtains build, pinned index and actual producer layout in this same run.
    let worker_out = str(base, "/worker-catalog");
    var worker: (const u8[:])[>..] = [exe[..], "catalog-worker", cache[..], "1.0.0.1", worker_out[..]];
    let _, evidence, worker_err = t.command(worker[..], ProcessOptions { cwd: base }, Exit.Code { 0 });
    // Independently calculated SHA-256 of the fixture index bytes.
    let digest = "6b31e1fbfc607d8b4e2d7472ce84e43846d8beb6038a4a0def5e6087e4e4f6e4";
    t.equal(evidence, str("1.0.0.1\t", digest[..], "\tbce45893fd50ecae7414ef38e1c4274587d217b0a53802da6776a69d439a806d\n"));
    t.equal(worker_err, "");
    var worker_tables: u8[>..] = [];
    t.check(read_file(str(worker_out, "/tables.json"), worker_tables));
    t.equal(worker_tables, tables);

    // Repeating the build must fail before replacing an existing destination.
    var before: u8[>..] = [];
    t.check(read_file(str(out, "/tables.json"), before));
    let _, duplicate_err = run_catalog(t, exe, cache, out, base, 1);
    t.check(find(duplicate_err, str(out, " already exists. Choose a new destination.")) >= 0);
    var after: u8[>..] = [];
    t.check(read_file(str(out, "/tables.json"), after));
    t.equal(after, before);

    // A missing indexed bundle publishes error status and exits nonzero.
    let broken = make_cache(t, base, "broken", false);
    let broken_out = str(base, "/broken-catalog");
    let _, broken_err = run_catalog(t, exe, broken, broken_out, base, 1);
    t.check(find(broken_err, str("Saved 0 tables to ", broken_out, "\n")) >= 0);
    t.check(find(broken_err, str("Check ", broken_out, "/tables.json for unreadable or missing tables.\n")) >= 0);
    var broken_tables: u8[>..] = [];
    t.check(read_file(str(broken_out, "/tables.json"), broken_tables));
    t.check(find(broken_tables[..], "\"status\": \"error\"") >= 0);
    t.check(find(broken_tables[..], "MissingBundleError: Bundle \\\"Bundles2/test.bundle.bin\\\" for \\\"Data/ItemClasses.datc64\\\" is missing") >= 0);
}
