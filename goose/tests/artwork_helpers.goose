import formats from "../formats";
import binary;
import std;
import os;
import testing;

fn artwork_vector<T>(t: T&, input: u8[:], sample: u8[:], optional: bool) {
    var tex = formats::Texture {};
    let reason = formats::decode_dds(tex, input);
    if optional && starts_with(reason, "DDS/PNG artwork requires") { t.omit(Omit.Skip, reason); return; }
    t.equal(reason, ""); t.equal(tex.w, 4); t.equal(tex.h, 4); t.equal(tex.rgba.len, 64);
    if tex.rgba.len == 64 { for i in 16 { t.bytes_equal(tex.rgba[4 * i..4 * i + 4], sample); } }
}
