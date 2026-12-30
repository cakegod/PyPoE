import formats from "../../formats";
import maintainer from "..";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import binary;
import std;
import json;
import testing;
import .maintainer_field_lineage_helpers;
fn native_weapon_source_cells(t: Test&) {
    let bc = game::schema(2, lineage_build, "BaseItemTypes"); let wc = game::schema(2, lineage_build, "WeaponTypes");
    var base = lineage_raw(bc); lineage_put(base, bc, "Id", 8); for ch in lineage_id { base.push(ch); base.push(0); } base.push(0); base.push(0); base.push(0); base.push(0);
    var weapon = lineage_raw(wc); lineage_put(weapon, wc, "BaseItemType", 0); lineage_put(weapon, wc, "DamageMin", 10); lineage_put(weapon, wc, "DamageMax", 20); lineage_put(weapon, wc, "Speed", 1600);
    let bsha = source::sha256_hex(base); let wsha = source::sha256_hex(weapon); let artifacts = [maintainer::LineageArtifact { "BaseItemTypes", "Data/Balance/BaseItemTypes.datc64", bsha, base }, maintainer::LineageArtifact { "WeaponTypes", "Data/Balance/WeaponTypes.datc64", wsha, weapon }];
    let drafts = "{{Item\n|metadata_id = Metadata/Items/Weapons/TestBow\n|class_id = Bow\n|physical_damage_min = 10\n|physical_damage_max = 20\n|attack_speed = 0.63\n|flavour_text = On the edge <<Whispers>>\n}}\n";
    let dsha = source::sha256_hex(drafts); let capture = maintainer::DraftCapture { "item", lineage_build, dsha, 1 }; var out = str("");
    t.check(maintainer::field_lineage(capture, drafts, "English", artifacts, 20, 65536, out));
    t.check(find(out, "\"source_reproduced\":3") >= 0); t.check(find(out, "\"unsupported\":1") >= 0); t.check(find(out, "\"mismatch\":0") >= 0); t.check(find(out, "\"source_column\":\"Speed\"") >= 0); t.check(find(out, "\"raw_value\":1600") >= 0); t.check(find(out, "declared_class_contract_raw_class_unverified") >= 0);
    let wrong = "{{Item\n|metadata_id = Metadata/Items/Weapons/TestBow\n|class_id = Amulet\n|physical_damage_min = 10\n|physical_damage_max = 20\n|attack_speed = 0.63\n}}\n"; let dsha2 = source::sha256_hex(wrong); let wcapture = maintainer::DraftCapture { "item", lineage_build, dsha2, 1 }; out.clear(); t.check(maintainer::field_lineage(wcapture, wrong, "English", artifacts, 20, 65536, out)); t.check(find(out, "\"source_reproduced\":0") >= 0); t.check(find(out, "\"held\":3") >= 0);
    var altered = copy(weapon); altered[4] ^= 1; let tampered = [artifacts[0], maintainer::LineageArtifact { "WeaponTypes", "Data/Balance/WeaponTypes.datc64", wsha, altered }]; out.clear(); out.append("untouched"); t.check(!(maintainer::field_lineage(capture, drafts, "English", tampered, 20, 65536, out))); t.equal(out[..], "untouched");
    var rendered = str(""); game::append_equipment_number(rendered, game::weapon_attack_speed(320), 100); t.equal(rendered[..], "3.13");
}
fn native_gem_header_lineage(t: Test&) {
    let base = lineage_gem_table("BaseItemTypes"); let classes = lineage_gem_table("ItemClasses"); let skills = lineage_gem_table("SkillGems"); let variants = lineage_gem_table("GemEffects"); let effects = lineage_gem_table("GrantedEffects");
    let bh = source::sha256_hex(base); let ch = source::sha256_hex(classes); let sh = source::sha256_hex(skills); let vh = source::sha256_hex(variants); let eh = source::sha256_hex(effects);
    let inputs = [maintainer::LineageArtifact { "BaseItemTypes", "Data/Balance/BaseItemTypes.datc64", bh, base }, maintainer::LineageArtifact { "ItemClasses", "Data/Balance/ItemClasses.datc64", ch, classes }, maintainer::LineageArtifact { "SkillGems", "Data/Balance/SkillGems.datc64", sh, skills }, maintainer::LineageArtifact { "GemEffects", "Data/Balance/GemEffects.datc64", vh, variants }, maintainer::LineageArtifact { "GrantedEffects", "Data/Balance/GrantedEffects.datc64", eh, effects }];
    let drafts = "{{Item\n|base_item_id = Metadata/Items/Gems/TestSkill\n|class_id = Active Skill Gem\n|gem_effect_id = TestVariant\n|skill_id = TestPlayer\n|gem_tier = 3\n|cast_time = 1.25\n|static_damage_multiplier = 150\n}}\n";
    let sha = source::sha256_hex(drafts); let cap = maintainer::DraftCapture { "gem", lineage_build, sha, 1 }; var out = str("");
    t.check(maintainer::field_lineage(cap, drafts, "English", inputs, 20, 65536, out)); t.check(find(out, "\"source_reproduced\":2") >= 0); t.check(find(out, "\"unsupported\":1") >= 0); t.check(find(out, "\"source_column\":\"CraftingLevel\"") >= 0); t.check(find(out, "\"source_column\":\"CastTime\"") >= 0); t.check(find(out, "\"variant_reference_start_byte\"") >= 0);
    let at = find(drafts, "TestPlayer"); let wrong = str(drafts[..at], "WrongPlayer", drafts[at + 10..]); let wrong_sha = source::sha256_hex(wrong); let bad = maintainer::DraftCapture { "gem", lineage_build, wrong_sha, 1 }; out.clear(); t.check(maintainer::field_lineage(bad, wrong, "English", inputs, 20, 65536, out)); t.check(find(out, "\"source_reproduced\":0") >= 0); t.check(find(out, "\"held\":2") >= 0);
    let support = lineage_gem_table("GrantedEffects", true); let support_sha = source::sha256_hex(support); let other = [inputs[0], inputs[1], inputs[2], inputs[3], maintainer::LineageArtifact { "GrantedEffects", "Data/Balance/GrantedEffects.datc64", support_sha, support }]; out.clear();
    t.check(maintainer::field_lineage(cap, drafts, "English", other, 20, 65536, out)); t.check(find(out, "\"source_reproduced\":1") >= 0); t.check(find(out, "\"held\":1") >= 0);
}
