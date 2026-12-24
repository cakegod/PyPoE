import std;
import dictionary;
import os;
import main from "..";
import formats from "../formats";
import game from "../game";
import gems from "../gems";
import storage from "../storage";
import release from "../release";
import source from "../source";
import testing from "../../tools/vendor/goose-test/testing";

fn test_incursion_titles(t: Test&) {
    t.equal(incursion_title("English", "QueensChambersII", "Royal Room"), "Royal Room (tier 2)");
    t.equal(incursion_title("French", "QueensChambersII", "Salle"), "Salle");
    t.equal(incursion_title("English", "UnknownIII", "Other"), "Other");
}

// Offline parity oracle from the Python release jobs for the pinned PoE 1 client.
// This includes ordering, primary and alternate titles, and every byte of wikitext.
fn test_poe1_batch_masteries_and_incursion(t: Test&) { check_poe1_batch(t); }

fn check_poe1_batch<T>(t: T&) {
    var root = str("");
    if !env("PYPOE_TEST_POE1_330092", root) || root.len == 0 { t.skip("requires offline PoE 1 build 3.30.0.9.2"); return; }
    var job = BatchPages { "", 0 };
    mastery_batch(root, "3.30.0.9.2", "English", job);
    t.equal(job.pages, 61);
    incursion_batch(root, "3.30.0.9.2", "English", job);
    t.equal(job.pages, 235); t.equal(job.skipped, 0); t.equal(job.held, 0); t.equal(job.local, 0);
    t.equal(source::sha256_hex(job.stream), "d52d04e20ddb177fab78f4b057b1a9443ff5006eefc8fca316a585eaf25a46f1");
    var maps = BatchPages { "", 0 };
    map_metadata_batch(root, "3.30.0.9.2", "English", "map-series", maps);
    map_metadata_batch(root, "3.30.0.9.2", "English", "atlas-nodes", maps);
    t.equal(maps.pages, 2);
    t.equal(source::sha256_hex(maps.stream), "606385c24fd0473118b0bd179375d01034c290f4f80167c37efcc7f68dfb8fc6");
}
