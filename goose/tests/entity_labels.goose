import knowledge from "../knowledge";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import gems from "../gems";
import game from "../game";
import storage from "../storage";
import profiling from "../profiling";
import patch_report from "../patch_report";
import main.bench.gem_semantics;
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_dense_entity_labels(t: Test&) {
    let columns = game::layout("Id:ref|string CastTime:int", 8);
    let raw = "\x03\0\0\0\x08\0\0\0\0\0\0\0\x7b\0\0\0\x08\0\0\0\0\0\0\0\xfe\xfe\xfe\xfe\0\0\0\0\0\0\0\0\x01\0\0\0\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbbA\0\0\0\0\0";
    let table = game::open_dat(raw, columns, 8);
    t.equal(table.count, 3);
    var names: const u8[:][>..] = []; var store = str("");
    entity_labels(table, "Id", names, store);
    t.equal(names.len, 3);
    t.equal(names[0], "A"); t.equal(names[1], "A"); t.equal(names[2], "");
    entity_labels(table, "Id", names, store);
    t.equal(names[0], "A"); t.equal(names[3], "A"); t.equal(names[5], "");
    let cast = table.column("CastTime");
    t.equal(entity_integer(table, 0, cast), 123);
    t.equal(entity_integer(table, 1, cast), 0);
    t.equal(entity_integer(table, 2, cast), 1);
    t.equal(entity_integer(table, -1, cast), 0);
}
