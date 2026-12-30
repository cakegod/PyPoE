import std;
import binary;
import game from "..";
import testing;

fn ints(columns: i64, data: i64[:]) -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, (data.len / columns) as u32);
    for value in data { binary::write_u32le(raw, value as! u32); }
    for i in 8 { raw.push(0xbb); }
    return raw;
}
