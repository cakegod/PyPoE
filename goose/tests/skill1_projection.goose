import knowledge from "../knowledge";
import profiling from "../profiling";
import std;
import os;
import game from "../game";
import storage from "../storage";
import formats from "../formats";
import gems from "../gems";
import release from "../release";
import source from "../source";
import main from "..";
import testing from "../../tools/vendor/goose-test/testing";

// A working copy of the retired renderer produced 128 entire wikitext bodies.
// Compare the entire ordered artifact, including quality.
fn test_pinned_skill1_projection(t: Test&) {
    var root = str(""); let patch = "3.30.0.9.2";
    if !env("PYPOE_TEST_POE1_CLIENT", root) || table_build(root, "") != patch { t.skip("set a complete pinned PoE 1 client"); return; }
    var raw = str("");
    with_skill1(root, patch, "English") { c =>
        for i in 128 {
            var err = str(""); var b = box("Skill", 39, false);
            let ok = skill1_effect(c, i, 0, err) { k, v => b.put(k, v); };
            if !ok { t.fail(str(i, ": ", err)); }
            b.close_box(); if i > 0 { raw.push('\n'); } format(raw, b.body, "\n");
        }
    };
    var out = str(""); if env("PYPOE_SKILL_TEST_OUTPUT", out) { t.truth(write_file(out, raw)); }
    t.equal(source::sha256_hex(raw)[..], "2dbebe6722eea87a41890a12d46200cf1e9a0b8efdb0ee194b058c421fc680a1");
}
