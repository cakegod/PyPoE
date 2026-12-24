import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import release from "../release";
import source from "../source";
import gems from "../gems";
import main from "..";
import testing from "../../tools/vendor/goose-test/testing";

fn test_pinned_poe1_currency_projection(t: Test&) {
    let patch = "3.30.0.9.2"; var root = str("");
    if !env("PYPOE_TEST_CLIENT", root) || table_build(root, "") != patch { t.skip("set a matching PoE 1 cache"); return; }
    let ids = ["Metadata/Items/Currency/CurrencyWeaponQuality",
        "Metadata/Items/MapFragments/CurrencyVaalFragment1_1",
        "Metadata/Items/MapFragments/CurrencyBreachFragmentFire",
        "Metadata/Items/DivinationCards/DivinationCardThreeFacesInTheDark",
        "Metadata/Items/DivinationCards/DivinationCardTheDrunkenAristocrat",
        "Metadata/Items/DivinationCards/DivinationCardPerfection",
        "Metadata/Items/Currency/CurrencyIncubationEssenceStackable",
        "Metadata/Items/Currency/Mushrune1"];
    let hashes = ["e1bdc29275f4013deb639f76241bc92b7b3a7ba9cb924c64df5ecc24f42201fb",
        "21548670afe24c7bca63ad3d5974483ed5e70f9ea7e62b2d590d17e24cf93473",
        "a61e023050fd026efd89f47788327a2f0f59ed62c3b696906dad8fe4d6acfcc9",
        "f6db4c3f26304b2bd83c7694abbf6a4eb2152828bb5f8e8a1161642dd2cbb4fd",
        "549fcba2e40fdeb1c071481473812e30c28cbb6db3eca95c85c740177de4af2e",
        "10b6debfb170aeed5370cbeb884478791d5d7405933af31e91deac4f274eb843",
        "3ddd6f54c707270ab4b5a327466d604791ed4d5cafd48bb7010456f9f5476cf6",
        "2fb6776194d80e8440bd9673be95e890562c75ceac4fb64af3f881f0e7136f0b"];
    let empty: const u8[:][] = [];
    let request = WikiRequest { "item", 1, empty, ids, empty, empty, "", false };
    var filter = item_filter("", "test"); var art = Drafts { [], [] }; var hits = 0;
    equipment_rows(root, patch, "English", request, false, [], false, art, filter, filter) { name, kind, id, body, hold, mapping =>
        t.equal(hold, ""); t.equal(mapping, false); t.equal(id, ids[hits]);
        t.equal(source::sha256_hex(body)[..], hashes[hits]); hits++;
    };
    t.equal(hits, ids.len);
}
