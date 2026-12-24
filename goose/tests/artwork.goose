import formats from "../formats";
import binary;
import std;
import os;
import testing from "../../tools/vendor/goose-test/testing";

fn artwork_vector<T>(t: T&, input: u8[:], sample: u8[:], optional: bool) {
    var tex = formats::Texture {};
    let reason = formats::decode_dds(tex, input);
    if optional && starts_with(reason, "DDS/PNG artwork requires") { t.skip(reason); return; }
    t.equal(reason, ""); t.equal(tex.w, 4); t.equal(tex.h, 4); t.equal(tex.rgba.len, 64);
    if tex.rgba.len == 64 { for i in 16 { t.bytes_equal(tex.rgba[4 * i..4 * i + 4], sample); } }
}

fn test_raw_channels_and_integrity(t: Test&) {
    artwork_vector(t, embed_file("fixtures/artwork/rg8.dds"), "\x04\x11\x00\xff", false);
    artwork_vector(t, embed_file("fixtures/artwork/bgra.dds"), "\x07\x04\x03\x5a", false);
    artwork_vector(t, embed_file("fixtures/artwork/bgrx.dds"), "\x07\x04\x03\xff", false);
    var tex = formats::Texture {};
    t.equal(formats::decode_dds(tex, "DDS "), "Invalid DDS header");
    t.equal(formats::decode_dds(tex, embed_file("fixtures/artwork/bgra.dds")[..150]), "Incomplete DDS pixel data");
}

fn test_compressed_artwork_pixels_and_png(t: Test&) {
    for data in [embed_file("fixtures/artwork/rgba.dds"), embed_file("fixtures/artwork/DXT3.dds"),
            embed_file("fixtures/artwork/DXT4.dds"), embed_file("fixtures/artwork/DXT5.dds"),
            embed_file("fixtures/artwork/bc3srgb.dds")] {
        artwork_vector(t, data, "\xff\x00\x00\x88", true);
    }
    artwork_vector(t, embed_file("fixtures/artwork/DXT1.dds"), "\xff\x00\x00\xff", true);
    let bc7 = embed_file("fixtures/artwork/bc7.dds");
    artwork_vector(t, bc7, "\xfe\x18\x28\x80", true);
    var tex = formats::Texture {};
    let reason = formats::decode_dds(tex, bc7);
    if starts_with(reason, "DDS/PNG artwork requires") { t.skip(reason); return; }
    t.equal(reason, "");
    let path = str(t.sandbox(), "/test.png");
    t.equal(formats::write_png(tex, path), "");
    var png: u8[>..] = [];
    t.truth(read_file(path, png)); t.truth(starts_with(png, "\x89PNG\r\n\x1a\n"));
    t.equal(formats::write_png(tex, path), "Cannot write PNG texture");
}

fn test_partial_blocks_preserve_pixels(t: Test&) {
    let source = [embed_file("fixtures/artwork/odd_rgba.dds"), embed_file("fixtures/artwork/odd_bc1.dds"), embed_file("fixtures/artwork/odd_bc3.dds")];
    let expected = [embed_file("fixtures/artwork/odd_rgba.rgba"), embed_file("fixtures/artwork/odd_bc1.rgba"), embed_file("fixtures/artwork/odd_bc3.rgba")];
    for input, i in source {
        var tex = formats::Texture {};
        let reason = formats::decode_dds(tex, input);
        if starts_with(reason, "DDS/PNG artwork requires") { t.skip(reason); return; }
        t.equal(reason, ""); t.equal(tex.w, 7); t.equal(tex.h, 5);
        t.bytes_equal(tex.rgba[..], expected[i]);
    }
}
