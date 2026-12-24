import knowledge from "../../knowledge";
import profiling from "../../profiling";
import fixtures_dat from "../../tests/fixtures_dat";
import game from "../../game";
import storage from "../../storage";
import gems from "../../gems";
import formats from "../../formats";
import release from "../../release";
import source from "../../source";
import main from "../..";
import std;
import binary;
import os;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_monster_number_policy(t: Test&) {
    var one = str(""); var two = str("");
    monster_number(one, false, "experience_multiplier", 0, 100, true);
    monster_number(two, false, "experience_multiplier", 0, 100, false);
    t.equal(one.len, 0);
    t.equal(two[..], "|experience_multiplier            = 0.0\n");
    one.clear();
    monster_number(one, true, "speed", 830, 1000, true);
    monster_number(one, true, "experience", 100, 100, true);
    monster_number(one, true, "damage", -1, 100, true);
    t.equal(one[..], "    [\"speed\"] = \"0.83\",\n    [\"experience\"] = \"1.0\",\n    [\"damage\"] = \"-0.01\",\n");
}

// A PoE 2 patch can omit columns. Unnamed varieties are still identified by
// metadata, and the wiki title encoding must not leak into template arguments.
fn test_sparse_poe2_monster_keeps_zero_distance_and_raw_id(t: Test&) {
    let schema = game::layout("Id:ref|string MinimumAttackDistance:int", 8);
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 1);
    binary::write_i64le(raw, 8);
    binary::write_u32le(raw, 0);
    raw.resize(raw.len + 8, 0xbb);
    for c in "M_A" { raw.push(c); raw.push(0); }
    raw.resize(raw.len + 4, 0);
    let primary = game::open_dat(raw, schema, 8);
    var tables = [primary, primary, primary, primary, primary];
    var drafts = Drafts { [], [] };
    var job = BatchPages { directory: "", offset: 0 };
    monster_page(tables, 0, false, false, drafts, job);
    t.equal(job.pages, 1);
    t.contains(job.stream[..], "Monster:M~A");
    t.contains(job.stream[..], "|metadata_id                      = M_A\n");
    t.contains(job.stream[..], "|minimum_attack_distance          = 0\n");
    t.equal(drafts.pages.len, 0);
}

fn test_monster_stats_and_file_name_follow_each_games_zero_policy(t: Test&) {
    let type_fields = game::layout("Id:ref|string", 8);
    var types = Fake {}; types.fake_init(8); types.fake_row();
    types.fake_text(0, 0, "Beast"); types.fake_finish();
    let monster_type = game::open_dat(types.data, type_fields, 8);
    let common = " Id:ref|string Name:ref|string ObjectSize:int MinimumAttackDistance:int MaximumAttackDistance:int ModelSizeMultiplier:int ExperienceMultiplier:int DamageMultiplier:int LifeMultiplier:int AttackSpeed:int";
    for first in [true, false] {
        let relations = if first { "MonsterTypesKey:ref|self ModsKeys:ref|list|int Part1_ModsKeys:ref|list|int Part2_ModsKeys:ref|list|int Endgame_ModsKeys:ref|list|int TagsKeys:ref|list|int GrantedEffectsKeys:ref|list|int" } else { "MonsterType:ref|self" };
        let description = str(relations, common);
        let fields = game::layout(description, 8);
        var raw = Fake {}; raw.fake_init(fields[fields.len - 1].offset + fields[fields.len - 1].size); raw.fake_row();
        for col in fields {
            if col.name == "Id" { raw.fake_text(0, col.offset, "Metadata/Monsters/Test"); }
            else if col.name == "Name" { raw.fake_text(0, col.offset, "Test"); }
            else if col.name == "ObjectSize" { raw.fake_int(0, col.offset, 1); }
            else if col.name == "MaximumAttackDistance" { raw.fake_int(0, col.offset, 4); }
            else if col.name == "ModelSizeMultiplier" || col.name == "DamageMultiplier" { raw.fake_int(0, col.offset, 100); }
            else if col.name == "LifeMultiplier" { raw.fake_int(0, col.offset, 150); }
            else if col.name == "AttackSpeed" { raw.fake_int(0, col.offset, 1200); }
        }
        raw.fake_finish();
        let data = game::open_dat(raw.data, fields, 8);
        var tables = [data, monster_type, monster_type, monster_type, monster_type];
        var drafts = Drafts { [], [] };
        monster_page(tables, 0, first, false, drafts, null);
        t.equal(drafts.pages.len, 1);
        t.equal(drafts.pages[0].label, "monster_Metadata_Monsters_Test.txt");
        let body = drafts.pages[0].body;
        t.contains(body, "Beast");
        t.equal(find(body, "minimum_attack_distance") >= 0, !first);
        t.equal(find(body, "experience_multiplier") >= 0, !first);
        t.contains(body, "|health_multiplier                = 1.5");
        t.contains(body, "|attack_speed                     = 1.2");
    }
}
