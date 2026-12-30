import game from "../game";
import storage from "../storage";
import os;
import std;
import json;
import binary;
import testing;
import .client_helpers;

fn mod_helpers(t: Test&) {
    let list = game::layout("Keys:ref|list|ref|out", 8);
    var data: u8[>..] = [];
    binary::write_u32le(data, 1);
    binary::write_u64le(data, 4);
    binary::write_u64le(data, 8);
    data.resize(28, 0xbb);
    for value in [0, -16843010, -0x101010101010102, 42] {
        binary::write_i64le(data, value);
        binary::write_i64le(data, 42);
    }
    let table = game::open_dat(data, list, 8);
    var keys = game::RowIndex {};
    let built = keys.build(table, list[0]);
    let key_shape = built && keys.count() == 3 && keys.lookup(0) == 0 && keys.lookup(-16843010) == 0 && keys.lookup(1) == -1;
    if !key_shape { t.check(false, "padded unsigned keys and sentinels"); }
    t.check(key_shape);
    data[76] = 0;
    var duplicates = game::RowIndex {};
    let duplicate_built = duplicates.build(table, list[0]);
    if duplicate_built { t.check(false, "duplicate list key"); }
    t.check(!duplicate_built);
    for patch, j in ["0.5.5.10", "1.0.0.1", "1.0.0.2.8"] {
        let codes = game::mod_domains(false, patch);
        let tablet = if j == 0 { 34 } else { 36 };
        let numbering = game::mod_code(codes, "tablet") == tablet && game::mod_code(codes, "Vault Key") == tablet + 2;
        if !numbering { t.check(false, "domain numbering"); }
        t.check(numbering);
        let descriptions = game::mod_csd(false, codes[tablet - 1], 1) == "tablet_stat_descriptions.csd" && game::mod_csd(false, codes[tablet + 1], 1) == "stat_descriptions.csd";
        if !descriptions { t.check(false, "tablet descriptions"); }
        t.check(descriptions);
    }
    let charts = game::mod_domains(true, "");
    let chart = game::mod_csd(true, charts[38], 1) == "map_stat_descriptions.csd" && game::mod_csd(true, charts[38], 37) == "deepwater_implicit_stat_descriptions.csd";
    if !chart { t.check(false, "chart generation"); }
    t.check(chart);
    for i in 6 {
        let matches = game::mod_matches(1, 1 + i % 2, i / 2, 0, 0, 0) && game::mod_matches(1, 1 + i % 2, i / 2, 0, 2, 2) == (i == 1 || i == 5);
        if !matches { t.check(false, "ruthless suffixes"); }
        t.check(matches);
    }
}

fn minimal_client(t: Test&) {
    var repo: u8[>..] = [];
    let root = if env("PYPOE_TEST_REPO", repo) && repo.len > 0 { str(repo, "/tests/fixtures/minimal_data") } else { str("tests/fixtures/minimal_data") };
    verify(t, root, 1, "", false);
}

fn external_client(t: Test&) {
    var root: u8[>..] = [];
    if !env("PYPOE_CLIENT_ROOT", root) || root.len == 0 {
        t.omit(Omit.Skip, "set PYPOE_CLIENT_ROOT, PYPOE_CLIENT_GAME, PYPOE_CLIENT_PATCH and optional PYPOE_CLIENT_CORE=1 for external client validation");
    }
    var game_text: u8[>..] = [];
    let have_game = env("PYPOE_CLIENT_GAME", game_text);
    if have_game && game_text != "1" && game_text != "2" { t.check(false, "PYPOE_CLIENT_GAME must be 1 or 2"); }
    let game = if have_game && game_text == "2" { 2 } else { 1 };
    var patch: u8[>..] = [];
    env("PYPOE_CLIENT_PATCH", patch);
    var core_text: u8[>..] = [];
    let core = env("PYPOE_CLIENT_CORE", core_text) && core_text == "1";
    verify(t, root, game, patch, core);
}
