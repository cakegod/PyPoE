import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import std;
import testing from "../../tools/vendor/goose-test/testing";

fn test_dds_extraction(t: Test&) {
    let root = t.sandbox();
    var stub = str("DDS ");
    stub.push_n(0, 124);
    t.write_fixture(root, "reference.dds", stub);
    t.bytes_equal(dds(root, "reference.dds"), stub);
    // Little-endian length and Python brotli.compress(b"DDS " + bytes(124)).
    t.write_fixture(root, "packed.dds", "\x80\0\0\0\x1b\x7f\x00\xf8\xa7\x01\x40\x88\xa6\x44\x6a\x81\x40\xad\x05");
    t.bytes_equal(dds(root, "packed.dds"), stub);
    t.write_fixture(root, "alias.dds", "*reference.dds");
    t.bytes_equal(dds(root, "alias.dds"), stub);
    t.write_fixture(root, "Icon.dds", "*icon.dds");
    t.write_fixture(root, "icon.dds", stub);
    t.write_fixture(root, "chain.dds", "*Icon.dds");
    t.bytes_equal(dds(root, "chain.dds"), stub);
}
