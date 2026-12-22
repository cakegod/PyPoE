import formats from "../formats";
import game from "../game";
import binary;
import std;

fn graph_bytes() -> u8[>..] {
    var raw: u8[>..] = [7, 8, 0];
    binary::write_u32le(raw, 0);  // no roots
    binary::write_u32le(raw, 1);
    for i in 17 { raw.push(0); } // group coordinates, flag and padding
    binary::write_u32le(raw, 1);
    for x in [9, 0, 0, 6] { binary::write_u32le(raw, x as u32); }
    for id in [42, 0, 65535, 0, 3, 5] {
        binary::write_u32le(raw, id as u32); binary::write_i32le(raw, -1);
    }
    return raw;
}

fn dat_bytes(word: i64) -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 9);
    let keys:    u16[9] = [42, 65535, 4, 42, 42, 0, 0, 5, 5];
    let offsets: u32[9] = [8, 22, 7, 12, 22, 8, 22, 8, 8];
    for key, i in keys {
        raw.push(0xff);  // graph-ID field deliberately unaligned
        binary::write_u16le(raw, key);
        if word == 4 { binary::write_u32le(raw, offsets[i]); }
        else { binary::write_u64le(raw, offsets[i]); }
    }
    for i in 8 { raw.push(0xbb); }
    // Empty string at 8, multilingual ID at 12, short ID at 22.
    for unit in [0, 0, 0x5217, 0xd83c, 0xdf39, 0, 0, 65, 0, 0] { binary::write_u16le(raw, unit as u16); }
    return raw;
}

fn main() {
    let raw = graph_bytes();
    var warnings: u8[>..]  = [];
    var wanted:   u32[>..] = [];
    fn no_group(id: i64, v: formats::PassiveGroup) {}
    let graph, error = formats::visit_passive_graph(raw, warnings, no_group) { id, node =>
        formats::psg_edges(node) { edge => wanted.push(edge.target); };
    };
    if error.len != 0 || wanted.len != 6 || warnings.len != 0 { abort("PSG selector fixture"); }
    for word in [4, 8] {
        var bytes = dat_bytes(word);
        let cols = game::layout("Unused:byte PassiveSkillGraphId:ushort Id:ref|string", word);
        let table = game::open_dat(bytes, cols, word);
        var result = game::PassiveRows {};
        let err = game::select_passive_rows(table, wanted, result);
        if err.len != 0 { abort(err); }
        for expected, i in [3, 6, 1, 6, -1, 7] {
            if game::passive_row(result, wanted[i]) != expected { abort("selected row precedence, repeated IDs and missing data"); }
        }
        if game::passive_row(result, 4) != -1 { abort("visited unrelated invalid Id"); }
        let id, ok = table.text(game::passive_row(result, 42), cols[2]);
        if !ok || id != "列🌹" { abort("Unicode Id"); }

        let invalid = game::select_passive_rows(table, [42 as u32, 4], result);
        if invalid != "Invalid PassiveSkills Id at row 2" || game::passive_row(result, 42) != -1 { abort("fail closed on selected invalid Id"); }
        let overflow = game::select_passive_rows(table, [65536 as u32], result);
        if overflow != "PassiveSkillGraphId 65536 out of range" || game::passive_row(result, 0) != -1 { abort("PSG ID narrowing"); }
        let repeat = game::select_passive_rows(table, [5 as u32], result);
        if repeat.len != 0 || game::passive_row(result, 42) != -1 || game::passive_row(result, 5) != 7 { abort("reuse after failed join"); }
        let empty = game::select_passive_rows(table, wanted[..0], result);
        if empty.len != 0 || game::passive_row(result, 5) != -1 { abort("empty selection did not clear old matches"); }
        let malformed = game::open_dat(bytes[..0], cols, word);
        if game::select_passive_rows(malformed, wanted, result) != "Invalid PassiveSkills layout" { abort("invalid table"); }
    }
}
