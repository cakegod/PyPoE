import fixtures_dat from "../../tests/fixtures_dat";
import profiling from "..";
import game from "../../game";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_rule_inputs(t: Test&) {
    var a = game::Descriptions {}; var b = game::Descriptions {};
    t.truth(a.index_text("x", "description\n2 x y\n1\n# # \"Old\"\nlang \"French\"\n1\n# # \"Autre\"\nno_description z", "English"));
    t.truth(b.index_text("x", "description\n2 x y\n1\n# # \"Old\"\nno_description z", "English"));
    t.truth(profiling::same_rules(a, b, "x"));
    t.truth(profiling::same_rules(a, b, "z"));
    t.truth(b.index_text("extra", "description\n2 x y\n1\n# 1 \"New\"", "English"));
    t.is_false(profiling::same_rules(a, b, "y"));
    t.is_false(profiling::same_rules(b, a, "x"));
}

fn test_reverse_connections(t: Test&) {
    var tree = game::PassiveTree {};
    tree.connect(tree.node(7), 5);
    tree.connect(tree.node(5), 99);
    tree.connect(tree.node(3), 5);
    tree.complete();
    let links = tree.connections(5);
    t.equal(links.len, 2);
    t.equal(links[0], 7);
    t.equal(links[1], 3);
    t.equal(tree.connections(7).len, 1);
}

fn test_level_owners(t: Test&) {
    let fields = game::layout("GrantedEffect:ref|out Level:int CostMultiplier:int", 8);
    var f = Fake {}; f.fake_init(24);
    for i in 3 { f.fake_row(); f.fake_ref(i, 0, i); f.fake_int(i, 16, 1); f.fake_int(i, 20, i % 2); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let swapped: i32[3] = [2, 1, 0];
    var changed: bool[>..] = [];
    t.truth(profiling::level_owners(table, table, profiling::Anchor { swapped, 3 }, changed));
    t.is_false(changed[0]); t.is_false(changed[1]); t.is_false(changed[2]);
    let moved: i32[3] = [1, 0, -1];
    changed.clear();
    var edits: profiling::ComponentEdit[>..] = [];
    t.truth(profiling::level_owners(table, table, profiling::Anchor { moved, 3 }, changed, false, edits));
    t.equal(edits.len, 2); t.equal(edits[0].owner, 1); t.equal(edits[0].before, 0);
    t.equal(edits[0].after, 1); t.equal(edits[0].field, 2);
    t.truth(changed[0]); t.truth(changed[1]); t.truth(changed[2]);
}

fn test_stat_set_levels(t: Test&) {
    let fields = game::layout("StatSet:ref|out GemLevel:int BaseMultiplier:int", 8);
    var f = Fake {}; f.fake_init(24);
    for i in 2 { f.fake_row(); f.fake_ref(i, 0, 0); f.fake_int(i, 16, i + 1); f.fake_int(i, 20, 100); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let owners: i32[1] = [0];
    let anchor = profiling::Anchor { owners, 1 };
    var changed: bool[>..] = [];
    var other = Fake {}; other.fake_init(24);
    other.fake_row(); other.fake_ref(0, 0, 0); other.fake_int(0, 16, 1); other.fake_int(0, 20, 100); other.fake_finish();
    let shorter = game::open_dat(other.data, fields, 8);
    t.truth(profiling::level_owners(table, shorter, anchor, changed, true));
    t.truth(changed[0]);
    changed.clear();
    f.fake_int(1, 16, 1);
    t.is_false(profiling::level_owners(table, shorter, anchor, changed, true));
}

fn test_indirect_tag_only(t: Test&) {
    var g = profiling::Graph {};
    g.table(3); g.table(1); g.table(1);
    g.relation(0, 1, 0);
    g.add(0, 0, 0); g.add(1, 0, 0);
    g.relation(0, 2, 1);
    g.add(1, 0, 0);
    var depth: i32[5] = [2, 2, 2, 1, 1];
    t.truth(profiling::indirect_tag_only(g, depth, 0, 1));
    t.is_false(profiling::indirect_tag_only(g, depth, 1, 1));
    t.is_false(profiling::indirect_tag_only(g, depth, 2, 1));
    depth[3] = 0;
    t.is_false(profiling::indirect_tag_only(g, depth, 0, 1));
    depth[3] = 1; depth[0] = 0;
    t.is_false(profiling::indirect_tag_only(g, depth, 0, 1));
}

fn test_quality_ownership(t: Test&) {
    let fields = game::layout("GrantedEffect:ref|out Stats:ref|list|ref|out StatsValuesPermille:ref|list|int AltStats:ref|list|ref|out AltStatValuesPermille:ref|list|int", 8);
    var f = Fake {}; f.fake_init(80);
    for i in 2 {
        f.fake_row(); f.fake_ref(i, 0, i); f.fake_ref(i, 16, 1); f.fake_ref(i, 24, 8 + 16 * i);
        for offset in [32, 48, 64] { f.fake_ref(i, offset, 0); f.fake_ref(i, offset + 8, 8); }
    }
    f.payload.resize(40, 0); put_u64(f.payload[..], 24, 1); f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let swap: i32[2] = [1, 0]; let same: i32[2] = [0, 1];
    let moved = profiling::Anchor { swap, 2 }; let stable = profiling::Anchor { same, 2 };
    var edits: profiling::ComponentEdit[>..] = [];
    t.truth(profiling::quality_edits(table, table, moved, moved, edits));
    t.equal(edits.len, 0);
    t.truth(profiling::quality_edits(table, table, moved, stable, edits));
    t.equal(edits.len, 2); t.equal(edits[0].owner, 1);
    f.fake_ref(1, 0, 0);
    t.is_false(profiling::quality_edits(table, table, moved, stable, edits));
}

fn test_non_render_columns(t: Test&) {
    t.truth(profiling::non_render_column("ActiveSkills.dat", "AiScript"));
    t.truth(profiling::non_render_column("ActiveSkills.dat", "AIFile"));
    t.truth(profiling::non_render_column("ItemVisualIdentity.dat", "InventorySoundEffect"));
    t.truth(profiling::non_render_column("Stats.dat", "Category"));
    t.is_false(profiling::non_render_column("ActiveSkills.dat", "Description"));
    t.is_false(profiling::non_render_column("Stats.dat", "Id"));
    t.is_false(profiling::non_render_column("Other.dat", "Category"));
}

fn test_rule_replay(t: Test&) {
    var a = game::Descriptions {}; var b = game::Descriptions {};
    t.truth(a.index_text("x", "description\n1 x\n1\n# \"Old {0}\"\ndescription\n2 p q\n1\n# # \"Pair\"", "English"));
    t.truth(b.index_text("x", "description\n1 x\n1\n# \"New {0}\"", "English"));
    var x = profiling::Replay {}; t.truth(x.replay(a, b, "x", 15, 20));
    t.equal(x.old[..], "Old 15"); t.equal(x.value[..], "Old 20"); t.equal(x.rules[..], "New 15"); t.equal(x.now[..], "New 20");
    t.is_false(x.replay(a, b, "p", 1, 2));
    t.is_false(x.replay(a, b, "unknown", 1, 2));
}
