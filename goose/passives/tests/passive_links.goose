import knowledge from "../../knowledge";
import profiling from "../../profiling";
import std;
import binary;
import os;
import main from "../..";
import formats from "../../formats";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import release from "../../release";
import source from "../../source";
import fixtures_dat from "../../tests/fixtures_dat";
import testing from "../../../tools/vendor/goose-test/testing";

fn tiny_graph(targets: u32[:]) -> u8[>..] {
    var raw: u8[>..] = [7, 8, 0];
    binary::write_u32le(raw, 0); binary::write_u32le(raw, 1);
    raw.push_n(0, 17); binary::write_u32le(raw, 4);
    for id in [1, 2, 3, 4] {
        binary::write_u32le(raw, id as u32);
        binary::write_u32le(raw, 0); binary::write_u32le(raw, 0);
        binary::write_u32le(raw, if id == 1 { targets.len as u32 } else { 0 });
        if id == 1 {
            for target in targets { binary::write_u32le(raw, target); binary::write_u32le(raw, 0); }
        }
    }
    return raw;
}

fn test_tree_links_use_visible_row_and_skip_trees_without_targets(t: Test&) {
    let dir = t.sandbox();
    var skills = Fake {}; skills.fake_init(18);
    let keys = [1, 2, 3, 2, 99, 2];
    for id, row in ["Root", "", "Only", "Visible", "Absent", "Hidden"] {
        skills.fake_row();
        skills.fake_text(row, 0, id); skills.fake_text(row, 8, id);
        skills.data[4 + row * 18 + 16] = keys[row] as u8;
    }
    skills.fake_finish();
    let sc = game::layout("Id:ref|string Name:ref|string PassiveSkillGraphId:ushort", 8);
    let p = game::open_dat(skills.data, sc, 8);
    var trees = Fake {}; trees.fake_init(16);
    for name, row in ["Empty", "Missing", "Default", "Atlas"] {
        trees.fake_row(); trees.fake_text(row, 0, name); trees.fake_text(row, 8, name);
        var targets: u32[>..] = [];
        if row == 1 { targets.push(4); }
        else if row == 2 { targets.append([2, 3, 4]); }
        else if row == 3 { targets.append([3, 2]); }
        t.truth(write_file(str(dir, "/", name, ".psg"), tiny_graph(targets)));
    }
    trees.fake_finish();
    let tc = game::layout("Id:ref|string PassiveSkillGraph:ref|string", 8);
    let g = game::open_dat(trees.data, tc, 8);
    let present, edges, starts, order, genesis = passive_graph_index(dir, p, g, false);
    t.truth(present[0]); t.is_false(present[4]);
    var fields = str(""); var issues = str("");
    fn field(k: u8[:], v: u8[:]) { if v.len > 0 { fields.append(str(k, "=", v, "\n")); } }
    passive2_tree_links(p, g, edges, order[starts[0]..starts[1]], issues, field);
    t.equal(issues, "");
    t.equal(fields, "tree1_id=Default\ntree1_connections=Visible,Only\ntree2_id=Atlas\ntree2_connections=Only,Visible\nconnections=Visible,Only\n");
    fields.clear();
    passive2_tree_links(p, g, edges, order[starts[4]..starts[5]], issues, field);
    t.equal(fields, "");
    var chosen = game::PassiveRows {};
    t.equal(game::select_passive_rows(p, [65535 as u32], chosen), "");
    t.equal(game::select_passive_rows(p, [65536 as u32], chosen), "PassiveSkillGraphId 65536 out of range");
}

fn test_exact_passive_selection_still_applies_id_filter(t: Test&) {
    var dat = Fake {}; dat.fake_init(16);
    for id, row in ["lava1", "lava2", "ice"] {
        dat.fake_row(); dat.fake_text(row, 0, id); dat.fake_text(row, 8, "Shared name");
    }
    dat.fake_finish(); let cols = game::layout("Id:ref|string Name:ref|string", 8);
    let table = game::open_dat(dat.data, cols, 8);
    var empty: const u8[:][>..] = [];
    let options = RowOptions {};
    let names = ["Shared name"]; let ids = ["ice"];
    for game_id in [1, 2] {
        let request = WikiRequest { "passive", game_id, names[..], empty[..], empty[..], empty[..], "^lava2$", false };
        let filtered = select_rows(table, request, options, "");
        t.equal(filtered.len, 1); t.equal(filtered[0], 1);
        let excluded = WikiRequest { "passive", game_id, empty[..], ids[..], empty[..], empty[..], "^lava", false };
        t.equal(select_rows(table, excluded, options, "").len, 0);
        let matched = WikiRequest { "passive", game_id, empty[..], ids[..], empty[..], empty[..], "ic", false };
        t.equal(select_rows(table, matched, options, "").len, 1);
    }
    // PoE 1 filters the combined result, whereas PoE 2 rejects a partial operand list.
    let mixed = ["ice", "lava2"];
    let first = WikiRequest { "passive", 1, empty[..], mixed[..], empty[..], empty[..], "^lava", false };
    let allowed = select_rows(table, first, options, "");
    t.equal(allowed.len, 1); t.equal(allowed[0], 1);
}
