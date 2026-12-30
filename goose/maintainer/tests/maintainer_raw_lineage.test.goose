import maintainer from "..";
import source from "../../source";
import game from "../../game";
import profiling from "../../profiling";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import binary;
import std;
import testing;
import .maintainer_raw_lineage_helpers;
fn crafting_raw(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::crafting_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    let capture = maintainer::WorldLineageCapture { build, game::layout_digest_for(2, build), "English" }; var calls = 0;
    t.check(maintainer::with_crafting_lineage(capture, inputs) { sources, rows =>
        calls++;
        t.check(find(sources, "EssenceMods") >= 0); t.check(find(sources, "declared_client_bytes") >= 0);
        t.check(find(rows, "0/OutcomeMods/0\tEssenceModRow:0\tOutcomeMods\tModifierRow:0") >= 0);
        t.check(find(rows, "0/OutcomeMods/1,OutcomeModWeights/1\tEssenceModRow:0\tessence outcome weight slot\tModifierRow:0\traw_value=9\tderived_exact_slot") >= 0);
        t.check(find(rows, "soulcore ordinary stat slot\tStatRow:0\traw_value=-3\tderived_exact_slot") >= 0);
        t.check(find(rows, "soulcore bonded stat slot shape\t=0:1\tmismatched_parallel_lengths\tunresolved") >= 0);
        t.check(find(rows, "\tprobability\t") < 0);
    });
    t.equal(calls, 1);
    var bad = copy(inputs); bad[0].sha256 = "0000000000000000000000000000000000000000000000000000000000000000";
    t.check(!(maintainer::with_crafting_lineage(capture, bad) { s, r => calls++; })); t.equal(calls, 1);
}
fn world_raw(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::world_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    let capture = maintainer::WorldLineageCapture { build, game::layout_digest_for(2, build), "English" }; var calls = 0;
    t.check(maintainer::with_world_lineage(capture, inputs) { sources, rows =>
        calls++; t.check(find(sources, "WorldAreas") >= 0);
        t.check(find(rows, "0/Connections/0\tAreaRow:0\tConnections\tAreaRow:0") >= 0);
        t.check(find(rows, "0/Connections/1\tAreaRow:0\tConnections\tAreaRow:0") >= 0);
        t.check(find(rows, "exporter connection candidate\tAreaRow:0") >= 0);
        t.check(find(rows, "named_enabled_flavour_unchecked") >= 0);
        t.check(find(rows, "traversable route") < 0);
    }); t.equal(calls, 1);
}
fn quest_raw(t: Test&) {
    var raw = str(""); var pins = str(""); var inputs: maintainer::PassiveTopologyInput[>..] = [];
    for name in maintainer::quest_tables {
        let start = raw.len; raw.append(dat(name)); let at = pins.len; pins.append(source::sha256_hex(raw[start..]));
        inputs.push(maintainer::PassiveTopologyInput { name, pins[at..], raw[start..] });
    }
    let capture = maintainer::WorldLineageCapture { build, game::layout_digest_for(2, build), "English" }; var calls = 0;
    t.check(maintainer::with_quest_lineage(capture, inputs) { sources, rows, index =>
        calls++; t.check(find(sources, "QuestRewards") >= 0);
        t.check(find(rows, "offer quest candidate\tQuestRow:0\tvia=QuestRewardOfferRow:0;item=ItemRow:0;no grant inference") >= 0);
        t.check(find(rows, "static reward stat slot\tStatRow:0\traw_value=17") >= 0);
        t.check(find(rows, "unsupported_column\tno gate inference\tunresolved") >= 0);
        let id, basis = maintainer::quest_lookup(index, "X"); t.equal(id, 0); t.equal(basis, "literal_quest_id");
        let hit = index.rewards.get(0); t.check(!!hit); if hit { t.equal(hit.count, 1); }
    }); t.equal(calls, 1);
}
fn passive_topology(t: Test&) {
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
    t.check(maintainer::with_passive_topology(capture, inputs, graphs) { sources, rows =>
        calls++; t.check(find(sources, "PSG\tX") >= 0); t.check(find(rows, "stored root\tPassivePosition:1:X#0") >= 0);
        t.check(find(rows, "stored arc\tPassivePosition:1:X#65536\tspline=-1\traw") >= 0);
        t.check(find(rows, "DAT row candidate\tPassiveRow:0\tunique_raw_graph_id\tcandidate") >= 0);
        t.check(find(rows, "\tprerequisite\t") < 0);
    }); t.equal(calls, 1);
    let broken = graph[..graph.len - 1]; let bad_pin = source::sha256_hex(broken); let bad = [maintainer::PassiveTopologyInput { "X", bad_pin, broken }];
    t.check(!(maintainer::with_passive_topology(capture, inputs, bad) { s, r => calls++; })); t.equal(calls, 1);
}
