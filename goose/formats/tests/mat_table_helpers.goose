import formats from "..";
import std;
import binary;
import testing;

fn sample() -> u8[>..] {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 2);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 0);
    binary::write_u64le(raw, 0);
    binary::write_u64le(raw, 1);
    binary::write_u64le(raw, 0xffffffffffffffff);
    binary::write_u32le(raw, 2);
    binary::write_u64le(raw, 5);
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

fn expect_error<T>(t: T&, raw: u8[:], message: u8[:]) {
    var table = formats::MatTable {};
    if formats::parse_mat_table(raw, table) { t.check(false, message); }
    t.check(find(table.error, message) >= 0);
}
