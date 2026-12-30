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
