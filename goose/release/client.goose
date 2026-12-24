namespace release;
import std;
import os;
import game from "../game";
import formats from "../formats";
import storage from "../storage";

fn indexed_present(index: storage::Index&, path: u8[:]) -> bool {
    let hit = index.entries.get(storage::key(path, index.seed));
    guard hit else { return false; }
    return hit.bundle >= 0;
}

// Storage-backed entry point used by native callers with a real client root.
// The pure builder tests exercise the same discovery and materialization code
// through callbacks, so this adapter stays independent of their fixtures.
fn build_client_catalog(input: BuildInput&, out: Catalog&) -> u8[>..] {
    let invalid = validate_input(input);
    if invalid.len > 0 { return invalid; }
    if !storage::index_present(input.root) {
        return str("An indexed PoE 2 client is required for table discovery");
    }
    let specs = game::catalog(2, input.build);
    var arena:     u8[>..]          = [];
    var requested: const u8[:][>..] = [];
    for spec in specs {
        if !ends_with(spec.name, ".dat") { continue; }
        formats::table_candidates(spec.name, 2, "English", 1, arena, requested);
    }
    var index = storage::Index {};
    var scan = storage::DirectoryScan { 2 };
    if !storage::index_data(input.root, requested[..], index, -1, scan) {
        return str("OSError: Could not read the bundle index.");
    }
    var entries:         TableFile[>..] = [];
    var discovery_arena: u8[>..]        = [];
    discover_tables(specs[..], scan.paths[..], discovery_arena, entries) { path => indexed_present(index, path) };
    return build_catalog_with(input, entries[..], out) { path, raw, failure =>
        let ok = storage::load(input.root, path, index, raw);
        if !ok {
            let name = index.bundle_name(index.bundle_number(path));
            if name.len > 0 {
                let file = str(name, ".bundle.bin");
                var region = storage::Region { 0, 0 };
                if storage::bundle_source(input.root, file, region) == 0 {
                    failure.append(str("MissingBundleError: Bundle \"Bundles2/", file, "\" for \"", path, "\" is missing"));
                }
            }
        }
        ok
    };
}
