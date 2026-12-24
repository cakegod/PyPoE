import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import binary;
import std;
import testing from "../../../tools/vendor/goose-test/testing";

const build = "1.0.0.1";
fn put(raw: u8[:], at: i64, value: i64, size: i64 = 8) {
    for i in size { raw[at + i] = ((value as! u64 >> (i * 8)) & 255) as u8; }
}
fn dat(name: u8[:]) -> u8[>..] {
    let columns = game::schema(2, build, name); if columns.len == 0 { abort(name); }
    let end = columns[columns.len - 1]; let width = end.offset + end.size;
    var bytes: u8[>..] = []; binary::write_u32le(bytes, 1); bytes.resize(4 + width, 0);
    for i in 8 { bytes.push(0xbb); } let base = 4 + width;
    for unit in [88, 0, 0] { binary::write_u16le(bytes, unit as u16); }
    for col in columns { if col.encoding == "ref|string" { put(bytes, 4 + col.offset, 8); } }
    fn list(key: u8[:], count: i64, element: i64, vals: i64[:]) {
        var col = game::Column { "", "", 0, 0, 0, game::Kind.Invalid, false }; for c in columns { if c.name == key { col = c; } }
        if col.name.len == 0 || !col.many { abort(key); }
        let start = bytes.len; put(bytes, 4 + col.offset, count); put(bytes, 4 + col.offset + 8, start - base);
        for value in vals { let n = bytes.len; bytes.resize(n + element, 0); put(bytes, n, value, min(element, 8)); }
    }
    if name == "EssenceMods" {
        list("OutcomeMods", 2, 16, [0, 0]); list("OutcomeModWeights", 2, 4, [7, 9]);
    } else if name == "SoulCoreStats" { list("Stats", 1, 16, [0]); list("StatsValues", 1, 4, [-3]); list("BondedStatsValues", 1, 4, [5]); }
    if name == "WorldAreas" { list("Connections", 2, 8, [0, 0]); }
    if name == "QuestStaticRewards" { list("RewardStats", 1, 16, [0]); list("RewardStatsValues", 1, 4, [17]); }
    return bytes;
}
fn test_crafting_raw(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::crafting_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    let capture = maintainer::WorldLineageCapture { build, game::layout_digest_for(2, build), "English" }; var calls = 0;
    t.truth(maintainer::with_crafting_lineage(capture, inputs) { sources, rows =>
        calls++;
        t.truth(find(sources, "EssenceMods") >= 0); t.truth(find(sources, "declared_client_bytes") >= 0);
        t.truth(find(rows, "0/OutcomeMods/0\tEssenceModRow:0\tOutcomeMods\tModifierRow:0") >= 0);
        t.truth(find(rows, "0/OutcomeMods/1,OutcomeModWeights/1\tEssenceModRow:0\tessence outcome weight slot\tModifierRow:0\traw_value=9\tderived_exact_slot") >= 0);
        t.truth(find(rows, "soulcore ordinary stat slot\tStatRow:0\traw_value=-3\tderived_exact_slot") >= 0);
        t.truth(find(rows, "soulcore bonded stat slot shape\t=0:1\tmismatched_parallel_lengths\tunresolved") >= 0);
        t.truth(find(rows, "\tprobability\t") < 0);
    });
    t.equal(calls, 1);
    var bad = copy(inputs); bad[0].sha256 = "0000000000000000000000000000000000000000000000000000000000000000";
    t.is_false(maintainer::with_crafting_lineage(capture, bad) { s, r => calls++; }); t.equal(calls, 1);
}
fn test_world_raw(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::world_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    let capture = maintainer::WorldLineageCapture { build, game::layout_digest_for(2, build), "English" }; var calls = 0;
    t.truth(maintainer::with_world_lineage(capture, inputs) { sources, rows =>
        calls++; t.truth(find(sources, "WorldAreas") >= 0);
        t.truth(find(rows, "0/Connections/0\tAreaRow:0\tConnections\tAreaRow:0") >= 0);
        t.truth(find(rows, "0/Connections/1\tAreaRow:0\tConnections\tAreaRow:0") >= 0);
        t.truth(find(rows, "exporter connection candidate\tAreaRow:0") >= 0);
        t.truth(find(rows, "named_enabled_flavour_unchecked") >= 0);
        t.truth(find(rows, "traversable route") < 0);
    }); t.equal(calls, 1);
}
fn test_quest_raw(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::quest_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    let capture = maintainer::WorldLineageCapture { build, game::layout_digest_for(2, build), "English" }; var calls = 0;
    t.truth(maintainer::with_quest_lineage(capture, inputs) { sources, rows, index =>
        calls++; t.truth(find(sources, "QuestRewards") >= 0);
        t.truth(find(rows, "offer quest candidate\tQuestRow:0\tvia=QuestRewardOfferRow:0;item=ItemRow:0;no grant inference") >= 0);
        t.truth(find(rows, "static reward stat slot\tStatRow:0\traw_value=17") >= 0);
        t.truth(find(rows, "unsupported_column\tno gate inference\tunresolved") >= 0);
        let id, basis = maintainer::quest_lookup(index, "X"); t.equal(id, 0); t.equal(basis, "literal_quest_id");
        let hit = index.rewards.get(0); t.truth(!!hit); if hit { t.equal(hit.count, 1); }
    }); t.equal(calls, 1);
}
fn test_passive_topology(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::topology_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    var graph: u8[>..] = [7, 8, 0]; binary::write_u32le(graph, 1); binary::write_u32le(graph, 0); binary::write_u32le(graph, 0); binary::write_u32le(graph, 1);
    for i in 17 { graph.push(0); } binary::write_u32le(graph, 1);
    for n in [0, 2, 3, 2] { binary::write_u32le(graph, n as u32); }
    for n in [0, 65536] { binary::write_u32le(graph, n as u32); binary::write_i32le(graph, -1); }
    let pin = source::sha256_hex(graph); let graphs = [maintainer::PassiveTopologyInput { "X", pin, graph }];
    let capture = maintainer::PassiveTopologyCapture { build, game::layout_digest_for(2, build) }; var calls = 0;
    t.truth(maintainer::with_passive_topology(capture, inputs, graphs) { sources, rows =>
        calls++; t.truth(find(sources, "PSG\tX") >= 0); t.truth(find(rows, "stored root\tPassivePosition:1:X#0") >= 0);
        t.truth(find(rows, "stored arc\tPassivePosition:1:X#65536\tspline=-1\traw") >= 0);
        t.truth(find(rows, "DAT row candidate\tPassiveRow:0\tunique_raw_graph_id\tcandidate") >= 0);
        t.truth(find(rows, "\tprerequisite\t") < 0);
    }); t.equal(calls, 1);
    let broken = graph[..graph.len - 1]; let bad_pin = source::sha256_hex(broken); let bad = [maintainer::PassiveTopologyInput { "X", bad_pin, broken }];
    t.is_false(maintainer::with_passive_topology(capture, inputs, bad) { s, r => calls++; }); t.equal(calls, 1);
}
