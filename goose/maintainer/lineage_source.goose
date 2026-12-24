namespace maintainer;
import source from "../source";
import std;
import dictionary;

// Captured source-local observations, never transitive game facts.
struct PassiveTopologyCapture { build: const u8[:], layout_sha256: const u8[:] }
struct PassiveTopologyInput { name: const u8[:], sha256: const u8[:], raw: const u8[:] }
struct WorldLineageCapture { build: const u8[:], layout_sha256: const u8[:], language: const u8[:] }
const topology_limit = 256 * 1024 * 1024;
const topology_source_limit = 64 * 1024 * 1024;
const topology_sources_header = "source\tkind\tlogical_name\tbytes\tsha256\tbuild\tlayout_sha256\tprovenance\n";
const topology_rows_header = "source\tlocator\tentity\trelation\tvalue\tdetail\tcertainty\n";
const world_sources_header = "source\tkind\tlogical_name\tbytes\tsha256\tbuild\tlayout_sha256\tdeclared_language\tprovenance\n";
fn topology_text(s: u8[:], empty: bool = false) -> bool {
    if (!empty && s.len == 0) || !source::valid_utf8(s) || starts_with(s, [0xef as u8, 0xbb, 0xbf]) { return false; }
    for ch in s { if ch < 32 || ch == 127 { return false; } }
    return true;
}
fn topology_source_id(inputs: PassiveTopologyInput[:], name: u8[:]) -> i64 {
    for input, i in inputs { if input.name == name { return i; } }
    return -1;
}
fn topology_inputs(inputs: PassiveTopologyInput[:], total: i64&) -> bool {
    var seen = dictionary<const u8[:], bool> {};
    for input in inputs {
        if input.name.len > 4096 || !topology_text(input.name) || seen.contains(input.name) ||
           input.raw.len == 0 || input.raw.len > topology_source_limit || total > 512 * 1024 * 1024 - input.raw.len ||
           !source::valid_sha256(input.sha256) || source::sha256_hex(input.raw) != input.sha256 { return false; }
        seen.insert(input.name, true); total += input.raw.len;
    }
    return true;
}
