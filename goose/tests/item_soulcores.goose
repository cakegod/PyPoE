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

fn test_item_stat_conditions_do_not_override_explicit_flags(t: Test&) {
    var values: game::Stat[>..] = [];
    values.push(game::Stat { "base_number_of_crossbow_bolts", 3, 3 });
    values.push(game::Stat { "local_physical_damage_+%", 7, 7 });
    values.push(game::Stat { "local_weapon_no_physical_damage", 1, 1 });
    item_stat_conditions(values); item_stat_conditions(values);
    t.equal(values.len, 4); t.equal(values[2].low, 1);
    t.equal(values[3].id, "quality_display_base_number_of_crossbow_bolts_is_gem"); t.equal(values[3].low, 0);
}

fn test_pinned_soulcore_item_shapes(t: Test&) {
    var root = str(""); let build = "1.0.1.2.2";
    if !env("PYPOE_TEST_POE2_CLIENT", root) || table_build(root, "") != build { t.skip("set a matching English 1.0.1.2.2 client"); }
    var data = str(""); var cols: game::Column[>..] = []; var tables: game::Table[>..] = [];
    wiki_tables(root, build, "English", 2, ["BaseItemTypes"], 1, data, cols, tables);
    let bases = tables[0]; var sources = ItemSoulcores {}; var tested = 0;
    for i in bases.count {
        let id = text_at(bases, i, "Id");
        if id != "Metadata/Items/SoulCores/RuneFire" && id != "Metadata/Items/SoulCores/IdolSpecial7" && id != "Metadata/Items/SoulCores/AmanamusGaze" { continue; }
        let review = item_soulcore_fields(sources, root, build, "English", bases, i) { name, value =>
            if ends_with(id, "RuneFire") && name == "augment_stat_text" {
                t.equal(value, "[[Martial Weapon]]: Adds 7 to 11 [[Fire]] Damage<br>Wand or Staff: [[Gain]] 14% of Damage as Extra [[Fire]] Damage<br>Armour: +14% to [[Fire Resistance]]"); tested++;
            }
            if ends_with(id, "IdolSpecial7") && name == "augment_stat_text" {
                t.contains(value, "Bucklers: [[Companion]]s gain [[Onslaught]] when you [[Parry]] (Hidden)"); tested++;
            }
            if ends_with(id, "AmanamusGaze") && name == "help_text" { t.contains(value, "in an Armour"); tested++; }
            if ends_with(id, "AmanamusGaze") && name == "augment_limit" { t.equal(value, "1 [[Ancient Augment]]"); tested++; }
        };
        t.equal(review[..], "");
    }
    t.equal(tested, 4);
}
