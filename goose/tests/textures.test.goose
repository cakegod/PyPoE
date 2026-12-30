import knowledge from "../knowledge";
import profiling from "../profiling";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import os;
import testing;

fn dds_extraction(t: Test&) {
    let root = t.temp_dir("", Scratch.Fresh);
    var stub = str("DDS ");
    stub.push_n(0, 124);
    t.fixture("reference.dds", stub, Scratch.At { root });
    t.bytes_equal(dds(root, "reference.dds"), stub);
    // Little-endian length and Python brotli.compress(b"DDS " + bytes(124)).
    t.fixture("packed.dds", "\x80\0\0\0\x1b\x7f\x00\xf8\xa7\x01\x40\x88\xa6\x44\x6a\x81\x40\xad\x05", Scratch.At { root });
    t.bytes_equal(dds(root, "packed.dds"), stub);
    t.fixture("alias.dds", "*reference.dds", Scratch.At { root });
    t.bytes_equal(dds(root, "alias.dds"), stub);
    t.fixture("Icon.dds", "*icon.dds", Scratch.At { root });
    t.fixture("icon.dds", stub, Scratch.At { root });
    t.fixture("chain.dds", "*Icon.dds", Scratch.At { root });
    t.bytes_equal(dds(root, "chain.dds"), stub);
}

fn artwork_representations(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh);
    let raw = embed_file("fixtures/artwork/odd_bc3.dds");
    t.fixture("reference.dds", raw, Scratch.At { dir });
    t.fixture("alias.dds", "*reference.dds", Scratch.At { dir });
    var imgs = Drafts { [], [] };
    page(imgs, "Icon.dds", "alias.dds");
    page(imgs, "Second.dds", "alias.dds");
    fn deliver(mode: u8[:]) -> u8[>..] {
        let path = str(dir, "/", mode);
        let stage = prepare_art(dir, imgs, path, mode);
        publish_art(stage, path, imgs.pages.len, true);
        return str(path, "/Icon.", mode);
    }
    t.file_bytes_equal(deliver("dds"), raw); t.file_bytes_equal(str(dir, "/dds/Second.dds"), raw);
    t.file_bytes_equal(deliver("md5sum"), "47c335cef0727e8a6c0f57af9f19a517");
    var tex = formats::Texture {};
    if starts_with(formats::decode_dds(tex, raw), "DDS/PNG artwork requires") { return; }
    var png: u8[>..] = []; t.check(read_file(deliver("png"), png));
    t.check(starts_with(png, "\x89PNG\r\n\x1a\n"));
    t.equal(png[19], 7); t.equal(png[23], 5);
    var cropped = formats::Texture { w: 78, h: 78 }; crop_art(tex, cropped);
    t.equal(cropped.w, 78); t.equal(cropped.h, 78);
    t.bytes_equal(cropped.rgba[..28], embed_file("fixtures/artwork/odd_bc3.rgba")[..28]);
    t.bytes_equal(cropped.rgba[28..32], "\0\0\0\0");
    t.bytes_equal(cropped.rgba[78 * 5 * 4..78 * 5 * 4 + 4], "\0\0\0\0");
}

fn flask_layers(t: Test&) {
    // Independent cropped/partial and full RGBA layer goldens, including
    // fully transparent, nearly transparent, opaque and mixed-alpha inputs.
    fn check_fixture(w: i64, h: i64, out_w: i64, out_h: i64, md5: u8[:]) {
        var tex = formats::Texture {}; tex.w = w; tex.h = h;
        let alpha: u8[7] = [0, 129, 255, 1, 128, 63, 254];
        for i in w * h * 4 { tex.rgba.push(if i % 4 == 3 { alpha[(i / 4) % 7] } else { ((i * 67 + (i / 4) * 29 + 11) & 255) as u8 }); }
        var result = formats::Texture { w: out_w, h: out_h }; flask_art(tex, result);
        t.equal(result.rgba.len, out_w * out_h * 4); t.bytes_equal(artwork_md5(result.rgba), md5);
    }
    check_fixture(10, 2, 4, 3, "9c82908843e7c13fc4eadd567108b17d");
    check_fixture(43, 7, 14, 7, "217effd6322daaf719fc99a4f5c7d174");
}
