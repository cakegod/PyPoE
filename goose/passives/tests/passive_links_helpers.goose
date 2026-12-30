import knowledge from "../../knowledge";
import profiling from "../../profiling";
import std;
import binary;
import os;
import main from "../..";
import formats from "../../formats";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import release from "../../release";
import source from "../../source";
import fixtures_dat from "../../tests/fixtures_dat";
import testing;

fn tiny_graph(targets: u32[:]) -> u8[>..] {
    var raw: u8[>..] = [7, 8, 0];
    binary::write_u32le(raw, 0); binary::write_u32le(raw, 1);
    raw.push_n(0, 17); binary::write_u32le(raw, 4);
    for id in [1, 2, 3, 4] {
        binary::write_u32le(raw, id as u32);
        binary::write_u32le(raw, 0); binary::write_u32le(raw, 0);
        binary::write_u32le(raw, if id == 1 { targets.len as u32 } else { 0 });
        if id == 1 {
            for target in targets { binary::write_u32le(raw, target); binary::write_u32le(raw, 0); }
        }
    }
    return raw;
}
