import std;
import os;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";
import client_test from "../../tests/client_test";

fn test_explicit_worker_both_games(t: Test&) {
    for env_key, i in ["PYPOE_TEST_POE1_330092", "PYPOE_TEST_POE2_10122"] {
        var root = str("");
        if !env(env_key, root) || root.len == 0 { t.skip(str("requires ", env_key)); return; }
        let game_id = str(i + 1);
        let patch = if i == 0 { "3.30.0.9.2" } else { "1.0.1.2.2" };
        let one = if i == 0 { "Metadata/Monsters/Bandits/BanditBossHeavyStrike_" } else { "Metadata/Monsters/Monkeys/MonkeyJungle" };
        let two = if i == 0 { "Metadata/Monsters/Bandits/BanditBossHeavyStrikeStandalone" } else { "Metadata/Monsters/Monkeys/MonkeyJunglePale" };
        let prefix = str("monster-rows-worker|", root, "|", patch, "|English|", game_id, "|");
        let dir = t.sandbox();
        let body, err = capture_at(t, dir, str(prefix, "template|2|1|2"), 0, "", 60000);
        t.equal(err.len, 0);
        let records = split(trim(body), '\n'); t.equal(records.len, 3);
        t.starts_with(records[0], str("[2,\"", two, "\",\"{{Monster"));
        t.starts_with(records[1], str("[1,\"", one, "\",\"{{Monster"));
        t.equal(records[0], records[2]);
        let lua, lua_err = capture_at(t, dir, str(prefix, "lua|1"), 0, "", 60000);
        t.equal(lua_err.len, 0); t.starts_with(lua, str("[1,\"", one, "\",\"return {"));
        let invalid_row = if i == 0 { 11016 } else { 3605 };
        let bad, reason = capture_at(t, dir, str(prefix, "template|1|", invalid_row), 1, "", 60000);
        t.equal(bad.len, 0); t.contains(reason, str("Monster row out of range: ", invalid_row));
    }
}

fn test_explicit_worker_rejects_bad_requests(t: Test&) {
    let dir = t.sandbox();
    for suffix in ["1|template|-1", "2|template|oops", "1|template", "2|xml|0", "0|template|0"] {
        let out, err = capture_at(t, dir, str("monster-rows-worker|missing||English|", suffix), 1);
        t.equal(out.len, 0);
        t.contains(err, if suffix == "0|template|0" { "Invalid monster draft game" } else if suffix == "2|xml|0" { "Invalid draft format" } else if suffix == "1|template" { "Select between 1 and 250" } else { "Invalid monster row" });
    }
}
