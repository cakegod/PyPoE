import std;
import os;
import dictionary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn local_client(root: u8[:]) {
    var d = GemData { root, "1.0.0.5.2", "English" };
    var err: u8[>..] = [];
    if !gem_catalogue(d, err) { abort(err); }
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    if !select_gems(d, "", "", choices, skipped, err) { abort(err); }
    if choices.len != 1441 || skipped != 94 { print(choices.len, " ", skipped); abort("named gem coverage"); }
    let base = gem_table(d, "BaseItemTypes");
    let effects = gem_table(d, "GrantedEffects");
    let variants = gem_table(d, "GemEffects");
    var index = SkillIndex {};
    if !load_skills(d, index, err) { abort(err); }
    let data = skill_data(d, index);
    var files = storage::Index {};
    var book = game::Descriptions {};
    var links = game::Links {};
    if !prepare_skill_files(data, choices, files, book, links, err) { abort(err); }
    var fixed = 0;
    var visible = 0;
    var uncut = 0;
    for choice in choices {
        if choice.gem < 0 { uncut++; continue; }
        if gem_ref(variants, choice.variant, "GrantedEffect") != choice.effect { abort("variant identity"); }
        var levels = GemLevels {};
        if !levels.join(data, choice, err) || levels.visible == 0 { print(gem_text(effects, choice.effect, "Id")); abort(err); }
        if levels.fixed > 1 { fixed++; }
        visible += levels.visible;
        var samples = SkillSamples {};
        if !sample_stats(data, levels.stat_set, levels.primary, levels, samples, err) {
            print(gem_text(effects, choice.effect, "Id")); abort(err);
        }
        var page = SkillPage {};
        let file = skill_file(data, choice.effect, book);
        if file < 0 { abort(gem_text(effects, choice.effect, "Id")); }
        if !skill_header(page, data, choice, levels, files, links) { print(gem_text(effects, choice.effect, "Id")); abort(page.error); }
        if !gem_mechanics(data, choice, levels, page.progression, page.bytes, err) { abort(err); }
        if !primary_stats(page, book, file, links, samples.rows[..], levels)
            || !skill_quality(page, data, choice, book, links, samples.rows[levels.first - 1..levels.visible])
            || !skill_sections(page, data, choice, levels, book, links, samples.rows[levels.first - 1..levels.visible])
            || !page.pack() {
            print(gem_text(effects, choice.effect, "Id")); abort(page.error);
        }
        let fields = page.fields[..];
        let variant = gem_text(variants, choice.variant, "Id");
        if variant == "AbidingHexSupport" {
            if gem_value(fields, "gem_tier") != "2" || gem_value(fields, "support_item_level") != "16" || gem_value(fields, "support_gem_category") != "Abiding Hex" { abort("support header"); }
        }
        if variant == "LightningArrow" && gem_value(fields, "projectile_speed") != "54" { abort("projectile speed"); }
        if variant == "Barrage" && (gem_value(fields, "item_class_id_restriction") != "Spear, Bow" || gem_value(fields, "equipment_requirement") != "[[Bow]]s, [[Spear]]s") { abort("equipment order"); }
        if variant == "AscendancyCommandWaterDjinnESRecharge" && gem_value(fields, "active_skill_name") != "Navira's Well" { abort("Djinn command"); }
        if variant == "CommandSquireShieldWall" && gem_value(fields, "active_skill_name") != "Bulwark" { abort("Squire command"); }
        if variant == "ArmourPiercingRounds" && !starts_with(gem_value(fields, "skill_section1_text"), "Cost: (2-17) Mana\nAttack Speed: 425% of base") { abort("triggered attack"); }
        if variant == "CommandSquireShieldWall" && !starts_with(gem_value(fields, "skill_section1_text"), "Attack Damage: (50-204)% of base") { abort("Squire hit"); }
        if variant == "SkeletalCleric" && (gem_value(fields, "skill_section1_name") != "Revive Skeleton" || gem_value(fields, "skill_section2_name") != "Heal") { abort("autonomous actions"); }
        if variant == "IceNova" {
            if gem_value(fields, "cast_time") != "1.0" || gem_value(fields, "active_skill_name") != "Ice Nova" || gem_value(fields, "gem_tags") != "Spell, AoE, Cold, Duration, Nova, Repeatable" { abort("skill header"); }
            if gem_value(fields, "skill_section1_name") != "Ice Nova" || gem_value(fields, "skill_section2_name") != "Cold-Infused" || !starts_with(gem_value(fields, "skill_section2_text"), "Deals (15-448) to (22-672) [[Cold]] Damage") { abort("Ice Nova sections"); }
            if !starts_with(gem_value(fields, "quality_type1_stat_text"), "(0-20)% more Damage with [[Hit Damage|Hits]]") { abort("Ice Nova quality"); }
            if !starts_with(page.summary, "Deals (6-131) to (8-196) [Cold] Damage") { abort(page.summary); }
            if levels.visible != 20 || levels.first != 1 || levels.stat_set != 33 { abort("Ice Nova levels"); }
            if gem_int(data.xp, levels.requirements.get(2), "Level") != 3 { abort("experience join"); }
            if gem_value(fields, "gem_level_count") != "20" || !starts_with(gem_value(fields, "gem_levels"), "\nlevel; field; value\n1; level_requirement; 0\n1; intelligence_requirement; 0\n1; cost_amounts; 7\n2; level_requirement; 3\n2; intelligence_requirement; 9\n") { abort("Ice Nova requirements"); }
        }
    }
    print(choices.len - uncut, " skills, ", visible, " visible levels, ", fixed, " fixed levels");
    if visible != 13592 || fixed != 8 { print(fixed); abort("fixed levels"); }
    if uncut != 43 { abort("uncut catalogue"); }
    for query in ["ice nova", "Metadata/Items/Gems/SkillGemIceNova"] {
        var choices: GemChoice[>..] = [];
        if !select_gems(d, query, "IceNovaPlayer", choices, skipped, err) || choices.len != 1 { abort(err); }
        let pick = choices[0];
        if gem_text(base, pick.base, "Name") != "Ice Nova" || gem_text(effects, pick.effect, "Id") != "IceNovaPlayer" { abort("wrong skill"); }
    }
    var other: GemChoice[>..] = [];
    if select_gems(d, "Ice Nova", "FireballPlayer", other, skipped, err) || other.len != 0 || find(err, "granted effect") < 0 { abort("effect selection"); }
    var reason: u8[>..] = [];
    if select_gems(d, "Uncut Skill Gem (Level 1)", "", other, skipped, reason) || !starts_with(reason, "Ambiguous gem name") { abort("ambiguous selection"); }
}

fn main() {
    let actions = [5, -1, 8, 2];
    let commandable = [false, false, true, false, false, true, false, false, false];
    for expected, j in [-1, 5, 2, -1] {
        let actual = command_action(actions, j - 1) { id => commandable[id] };
        if actual != expected { abort("zero-based command index"); }
    }
    var idx = game::RowLinks {};
    idx.init(3, 5);
    for owner, i in [2, 0, 2, 1, 0] { idx.add(owner, i); }
    var found: i64[>..] = [];
    idx.rows(2) { row => found.push(row); };
    if found.len != 2 || found[0] != 0 || found[1] != 2 { abort("interleaved rows"); }
    idx.rows(-1) { row => abort("absent owner"); };
    var levels = GemAxis {};
    if !levels.put(3, 0) || !levels.put(1, 1) || levels.consecutive() != 1 { abort("sparse axis"); }
    if levels.put(3, 2) || levels.put(0, 2) || !levels.put(2, 2) || levels.consecutive() != 3 || levels.get(3) != 0 { abort("duplicate or misaligned level"); }
    if gem_limit(19, true) != 1 || gem_limit(20, true) != 20 || gem_limit(40, false) != 20 || gem_limit(0, true) != 0 { abort("support levels"); }
    for root in args()[1..] { local_client(root); }
}
