import release from "..";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import binary;
import std;
import process;
import testing;

fn special_lang() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 1);
    binary::write_u32le(raw, 0);
    // "Français", astral U+1F600, "fr-FR", empty short code.
    for unit in [70, 114, 97, 110, 231, 97, 105, 115, 0, 0xd83d, 0xde00, 0, 102, 114, 45, 70, 82, 0, 0] {
        binary::write_u16le(raw, unit as u16);
    }
    binary::write_u32le(raw, 1);
    binary::write_u32le(raw, 0);
    binary::write_u32le(raw, 0xffffffff);
    return raw;
}

fn special_mat() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 9007199254740991);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u64le(raw, 9007199254740992);
    binary::write_u64le(raw, 9007199254740993);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 19);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 0);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u32le(raw, 0);
    binary::write_u16le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u16le(raw, 0);
    binary::write_u16le(raw, 65535);
    return raw;
}
