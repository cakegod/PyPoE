import std;
import os;
import dictionary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn local_client<T>(t: T&, root: u8[:]) {
    var err: u8[>..] = [];
    var tables = storage::Index {};
    var plan = GemTablePlan { tables };
    var d = GemData { root, "1.0.0.5.3", "English" };
    if !plan.gem_catalogue(d, err) { t.fail(err); }
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    if !select_gems(d, "", "", choices, skipped, err) { t.fail(err); }
    t.equal(choices.len, 1441);
    t.equal(skipped, 94);
    if d.tables.contains("ActiveSkills") || d.tables.contains("MonsterVarieties") { t.fail("eager table load"); }
    let base = gem_table(d, "BaseItemTypes");
    let effects = gem_table(d, "GrantedEffects");
    let variants = gem_table(d, "GemEffects");
    var index = SkillIndex {};
    var cache = storage::BlockCache { root: d.root };
    var files = storage::Index { cache: cache };
    var book = game::Descriptions {};
    var links = game::Links {};
    let resources = GemResources { index, files, book, links };
    if !plan.prepare_gems(d, choices, resources, err) { t.fail(err); }
    if !d.tables.contains("ActiveSkills") || d.tables.contains("MonsterVarieties") { t.fail("command tables outlive action resolution"); }
    let data = skill_data(d, resources.index);
    var fixed = 0;
    var visible = 0;
    var uncut = 0;
    var held = 0;
    var internal = 0;
    for choice in choices {
        if choice.gem < 0 { uncut++; continue; }
        if gem_ref(variants, choice.variant, "GrantedEffect") != choice.effect { t.fail("variant identity"); }
        var levels = GemLevels {};
        var page = SkillPage {};
        var audit = GemAudit {};
        if !project_gem(data, choice, resources, page, levels, audit) || levels.visible == 0 || audit.failed {
            t.fail(str(gem_text(effects, choice.effect, "Id"), ": ", page.error));
        }
        var decoded: GemField[>..] = [];
        var bytes:   u8[>..]       = [];
        if !audit.rendered(page, gem_format_fields(page.fields), decoded, bytes) || audit.failed {
            t.fail(str(gem_text(effects, choice.effect, "Id"), " ", audit.reasons, ": ", page.error));
        }
        if gem_text(effects, choice.effect, "Id") == "FireballPlayer" {
            t.equal(gem_value(page.fields, "gem_min_level"), "3");
            t.truth(find(page.summary, "Deals (9-266) to (13-399)") >= 0);
        }
        if levels.fixed > 1 { fixed++; }
        visible += levels.visible;
        if audit.internal.len > 0 { internal++; }
        else if audit.items.len > 0 { held++; }
        let fields = page.fields[..];
        let variant = gem_text(variants, choice.variant, "Id");
        if variant == "DetonateMinion" && find(audit.reasons, "Unprojected") >= 0 { t.fail("single-level gem"); }
        if variant == "Hydra" && (levels.fixed != 8 || audit.reasons.len > 0) { t.fail("fixed gem with level-one stat rows"); }
        if variant == "SupportUnknown1" {
            if gem_value(fields, "drop_level") != "1" || gem_value(fields, "required_level") != "1" || levels.support { t.fail("placeholder keeps item levels"); }
        }
        if variant == "AbidingHexSupport" {
            if gem_value(fields, "gem_tier") != "2" || gem_value(fields, "support_item_level") != "16" || gem_value(fields, "support_gem_category") != "Abiding Hex" { t.fail("support header"); }
        }
        if variant == "LightningArrow" && gem_value(fields, "projectile_speed") != "54" { t.fail("projectile speed"); }
        if variant == "Barrage" && (gem_value(fields, "item_class_id_restriction") != "Spear, Bow" || gem_value(fields, "equipment_requirement") != "[[Bow]]s, [[Spear]]s") { t.fail("equipment order"); }
        if variant == "AscendancyCommandWaterDjinnESRecharge" && gem_value(fields, "active_skill_name") != "Navira's Well" { t.fail("Djinn command"); }
        if variant == "ArmourPiercingRounds" && !starts_with(gem_value(fields, "skill_section1_text"), "Cost: (2-17) Mana\nAttack Speed: 425% of base") { t.fail("triggered attack"); }
        if variant == "CommandSquireShieldWall" && gem_value(fields, "active_skill_name") != "Bulwark" { t.fail("Squire command"); }
        if variant == "CommandSquireShieldWall" && !starts_with(gem_value(fields, "skill_section1_text"), "Attack Damage: (50-204)% of base") { t.fail("Squire hit"); }
        if variant == "SkeletalCleric" && (gem_value(fields, "skill_section1_name") != "Revive Skeleton" || gem_value(fields, "skill_section2_name") != "Heal") { t.fail("autonomous actions"); }
        if variant == "IceNova" {
            if gem_value(fields, "cast_time") != "1.0" || gem_value(fields, "active_skill_name") != "Ice Nova" || gem_value(fields, "gem_tags") != "Spell, AoE, Cold, Duration, Nova, Repeatable" { t.fail("skill header"); }
            if gem_value(fields, "skill_section1_name") != "Ice Nova" || gem_value(fields, "skill_section2_name") != "Cold-Infused" || !starts_with(gem_value(fields, "skill_section2_text"), "Deals (15-448) to (22-672) [[Cold]] Damage") { t.fail("Ice Nova sections"); }
            t.equal(gem_value(fields, "quality_type1_stat_text"), "(1-20)% more Damage with [[Hit Damage|Hits]] against Enemies that are [[Chill]]ed");
            t.equal(gem_value(fields, "advanced_thaumaturgy_stat_text"), "(0-20)% chance to not remove an [[Infusion]] but still count as consuming them");
            if !starts_with(page.summary, "Deals (6-131) to (8-196) [Cold] Damage") { t.fail(page.summary); }
            if levels.visible != 20 || levels.first != 1 || levels.stat_set != 33 { t.fail("Ice Nova levels"); }
            if gem_int(data.xp, levels.requirements.get(2), "Level") != 3 { t.fail("experience join"); }
            if gem_value(fields, "gem_level_count") != "20" || !starts_with(gem_value(fields, "gem_levels"), "\nlevel; field; value\n1; level_requirement; 0\n1; intelligence_requirement; 0\n1; cost_amounts; 7\n2; level_requirement; 3\n2; intelligence_requirement; 9\n") { t.fail("Ice Nova requirements"); }
        }
    }
    t.equal(visible, 13592);
    t.equal(fixed, 8);
    t.equal(held, 368);
    t.equal(internal, 58);
    t.equal(uncut, 43);
    for query in ["ice nova", "Metadata/Items/Gems/SkillGemIceNova"] {
        var choices: GemChoice[>..] = [];
        if !select_gems(d, query, "IceNovaPlayer", choices, skipped, err) { t.fail(err); }
        t.equal(choices.len, 1);
        let pick = choices[0];
        if gem_text(base, pick.base, "Name") != "Ice Nova" || gem_text(effects, pick.effect, "Id") != "IceNovaPlayer" { t.fail("wrong skill"); }
    }
    var other: GemChoice[>..] = [];
    let selected = select_gems(d, "Ice Nova", "FireballPlayer", other, skipped, err);
    t.truth(!selected);
    t.equal(other.len, 0);
    t.contains(err, "granted effect");
    var reason: u8[>..] = [];
    let ambiguous = select_gems(d, "Uncut Skill Gem (Level 1)", "", other, skipped, reason);
    t.truth(!ambiguous);
    t.truth(starts_with(reason, "Ambiguous gem name"));
}

fn test_skills_core(t: Test&) {
    let actions = [5, -1, 8, 2];
    let commandable = [false, false, true, false, false, true, false, false, false];
    for expected, j in [-1, 5, 2, -1] {
        let actual = command_action(actions, j - 1) { id => commandable[id] };
        t.equal(actual, expected);
    }
    var idx = game::RowLinks {};
    idx.init(3, 5);
    for owner, i in [2, 0, 2, 1, 0] { idx.add(owner, i); }
    var found: i64[>..] = [];
    idx.rows(2) { row => found.push(row); };
    t.equal(found.len, 2);
    t.equal(found[0], 0);
    t.equal(found[1], 2);
    var absent = 0;
    idx.rows(-1) { row => absent++; };
    t.equal(absent, 0);
    var levels = GemAxis {};
    t.truth(levels.put(3, 0));
    t.truth(levels.put(1, 1));
    t.equal(levels.consecutive(), 1);
    t.truth(!levels.put(3, 2));
    t.truth(!levels.put(0, 2));
    t.truth(levels.put(2, 2));
    t.equal(levels.consecutive(), 3);
    t.equal(levels.get(3), 0);
    t.equal(gem_limit(19, true), 1);
    t.equal(gem_limit(20, true), 20);
    t.equal(gem_limit(40, false), 20);
    t.equal(gem_limit(0, true), 0);
}

fn test_local_client(t: Test&) {
    var roots: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 {
        t.skip("set PYPOE_TEST_POE2_CLIENT to newline-separated PoE 2 client directories for external root checks");
    }
    var count = 0;
    for line in split(roots, '\n') {
        let root = trim(line);
        if root.len == 0 { continue; }
        local_client(t, root);
        count++;
    }
    if count == 0 { t.skip("no root paths in PYPOE_TEST_POE2_CLIENT"); }
}
