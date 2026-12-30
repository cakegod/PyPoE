import game from "../../game";
import profiling from "..";
import testing;
import dictionary;
import std;

fn render_index(t: Test&) {
    let a = "{{Item\n|name = Ring\n|metadata_id = Metadata/Items/A\n}}";
    let b = "{{Item\n|name = Ring\n|metadata_id = Metadata/Items/B\n}}";
    let text = str(a, "\n\n", b, "\n");
    var drafts = profiling::ItemDrafts {};
    t.check(drafts.index_items(text));
    t.equal(drafts.ids.len, 2);
    t.equal(drafts.ids[1], "Metadata/Items/B");
    let hit = drafts.pages.get(drafts.ids[0]);
    guard hit else { t.check(false); return; }
    t.equal(hit, a);
}

fn reject_incomplete_drafts(t: Test&) {
    let a = "{{Item\n|metadata_id = Metadata/Items/A\n}}";
    let duplicate = str(a, "\n\n", a);
    for input in ["", "{{Item\n|name = Ring\n}}", "{{Item\n|metadata_id = Metadata/Items/A",
                  "{{Item\n|metadata_id = Metadata/Items/A\n|metadata_id = Metadata/Items/B\n}}", duplicate[..]] {
        var drafts = profiling::ItemDrafts {};
        t.check(!(drafts.index_items(input)));
    }
}

fn render_topics(t: Test&) {
    var mods = profiling::ItemDrafts {};
    t.check(mods.index_items("{{Mod\n|id     = Strength1\n|name   = Strong\n}}", "mod"));
    t.equal(mods.ids[0], "Strength1");
    var passives = profiling::ItemDrafts {};
    t.check(passives.index_items("{{Passive skill\n|id = Shield\n}}", "passive"));
    t.equal(passives.ids[0], "Shield");
    var gems = profiling::ItemDrafts {};
    let stream = "{{Item\n|metadata_id = Metadata/Items/Gems/A\n|gem_effect_id = X\n|gem_stats =\nlevel ; value\n1 ; 5\n}}\n\n{{Item\n|metadata_id = Metadata/Items/Gems/A\n|gem_effect_id = Y\n}}";
    t.check(gems.index_items(stream, "gem"));
    t.equal(gems.ids.len, 2);
    var staff = profiling::ItemDrafts {};
    t.check(staff.index_items("{{Item\n|metadata_id = Metadata/items/Gems/Staff\n}}", "gem"));
    t.equal(staff.ids[0], "Metadata/items/Gems/Staff");
    t.equal(gems.ids[1], "Metadata/Items/Gems/A#Y");
    var fields = profiling::DraftFields {};
    let page = gems.pages.get(gems.ids[0]);
    guard page else { t.check(false); return; }
    t.check(fields.parse_fields(page));
    let stats = fields.values.get("gem_stats");
    guard stats else { t.check(false); return; }
    t.equal(stats, "level ; value\n1 ; 5");
    var bad = profiling::DraftFields {};
    t.check(!(bad.parse_fields("{{Mod\n|id = A\n|id = B\n}}")));
}

fn field_sources(t: Test&) {
    t.equal(profiling::source_column("mod", "stat1_min")[..], "Stat1Min");
    t.equal(profiling::source_column("passive", "stat2_value")[..], "Stat2Value");
    t.equal(profiling::source_column("item", "required_strength")[..], "ReqStr");
    t.equal(profiling::source_column("gem", "cast_time")[..], "CastTime");
    t.equal(profiling::source_column("mod", "stat_text").len, 0);
    t.equal(profiling::source_column("passive", "connections").len, 0);
}

fn empty_render_field(t: Test&) {
    var f = profiling::DraftFields {};
    t.check(f.parse_fields("{{Mod\n|id = A\n|stat_text = \n}}"));
    let value = f.values.get("stat_text");
    guard value else { t.check(false); return; }
    t.equal(value.len, 0);
    t.check(!(f.values.contains("name")));
}

fn derived_stat_inputs(t: Test&) {
    var a = profiling::DraftFields {}; var b = profiling::DraftFields {};
    t.check(a.parse_fields("{{Mod\n|stat_text = Old\n|stat1_min = 5\n|stat1_max = 8\n}}"));
    t.check(b.parse_fields("{{Mod\n|stat_text = New\n|stat1_min = 7\n|stat1_max = 8\n}}"));
    t.check(profiling::stat_text_input(a, b, "stat1_min"));
    t.check(!(profiling::stat_text_input(a, b, "stat1_max")));
    t.check(!(profiling::stat_text_input(a, b, "name")));
    t.check(!(profiling::stat_text_input(a, a, "stat1_min")));
}

fn source_context(t: Test&) {
    t.check(profiling::tree_field("connections"));
    t.check(profiling::tree_field("tree1_connections"));
    t.check(profiling::tree_field("tree12_id"));
    t.check(!(profiling::tree_field("tree_id")));
    t.check(!(profiling::tree_field("tree1_icon")));
    t.check(!(profiling::tree_field("stat_text")));
}
