import fixtures_dat from "./fixtures_dat";
import binary;
import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn check_text<T>(t: T&, actual: u8[:], wanted: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, wanted, file, line);
}

fn test_rendered_fields(t: Test&) {
    var page = SkillPage {};
    page.field("name", "Rune");
    page.field("gem_description", "A | B");
    page.field("skill_section1_text", "  Fire  \n  Cold");
    page.field("quality_type1_stat_text", "Bonus<br>Second");
    page.progression.count = 2;
    page.progression.rows.push(GemRow { "gem_levels", 2, 0, "level_requirement", "9" });
    page.progression.rows.push(GemRow { "gem_stats", 0, 1, "fire_damage", "7" });
    page.progression.rows.push(GemRow { "gem_level_text", 1, 0, "text", "Burn | freeze" });
    if !page.pack() { t.fail(page.error); }
    let text = gem_format_fields(page.fields);
    var audit = GemAudit {};
    var fields: GemField[>..] = [];
    var bytes:  u8[>..]       = [];
    if !audit.rendered(page, text, fields, bytes) || audit.failed { t.fail(page.error); }
    check_text(t, gem_value(fields, "gem_description"), "A | B");
    check_text(t, gem_value(fields, "skill_section1_text"), "Fire\nCold");
    check_text(t, gem_value(fields, "quality_type1_stat_text"), "Bonus<br>Second");
    check_text(t, gem_value(fields, "gem_stats[0].fire_damage"), "7");
    check_text(t, gem_value(fields, "gem_levels[1]"), "True");
    check_text(t, gem_value(fields, "gem_levels[2].level_requirement"), "9");
    check_text(t, gem_value(fields, "gem_level_text[1]"), "Burn | freeze");
    var broken: u8[>..] = [];
    format_replaced(broken, text, "fire_damage", "cold_damage");
    if !audit.rendered(page, broken, fields, bytes) || !audit.failed { t.fail("missing round trip error"); }
    t.equal(audit.items.len, 1);
    check_text(t, audit.items[0].check, "wikitext_round_trip");
}

fn test_internal_gems(t: Test&) {
    t.named("placeholder_effect") { check_text(t, internal_gem("DoLiterallyNothingPlayer", ""), "Placeholder effect"); };
    t.named("removed_skill") { check_text(t, internal_gem("UnusablePlayer", "[DNT]"), "Removed skill"); };
    t.named("playtest_attack") { check_text(t, internal_gem("PlaytestAttack", ""), "Playtest skill"); };
    t.named("playtest_slam") { check_text(t, internal_gem("PlaytestSlam", ""), "Playtest skill"); };
    t.named("playtest_spell") { check_text(t, internal_gem("PlaytestSpell", ""), "Playtest skill"); };
    t.named("disabled_description") { check_text(t, internal_gem("Other", "[DNT] Disabled"), "Primary description marked internal by the client"); };
    t.named("unused_description") { check_text(t, internal_gem("Other", "[UNUSED] Secret"), "Primary description marked internal by the client"); };
    t.named("normal_marker") { check_text(t, internal_gem("Other", "Normal [DNT]"), ""); };
}

fn test_placeholders_and_sections(t: Test&) {
    t.equal(gem_placeholder("Summon {12}"), true);
    t.equal(gem_placeholder("Summon {}"), false);
    t.equal(gem_placeholder("Summon {type}"), false);
    t.equal(section_contains("Power 10", "Power 1"), false);
    t.equal(section_contains("First\nPower 1\nLast", "Power 1"), true);
}

fn test_repeated_sections(t: Test&) {
    let sections = [SectionBlock { "hit", "Fire\nDamage" }, SectionBlock { "blast", "Cold\nDamage" }];
    let sources = [SectionSource { 0, "Fire\nDamage" }, SectionSource { 1, "Cold\nDamage" }];
    var overlap = GemAudit {};
    overlap.check_repeated(sections, sources);
    check_text(t, overlap.reasons, "");
    overlap.check_repeated(sections, sources[..1]);
    check_text(t, overlap.reasons, "Repeated lines across sections");
}

fn test_axes(t: Test&) {
    var levels = GemLevels {};
    let _ = levels.primary.put(1, 0);
    let _ = levels.primary.put(2, 1);
    let _ = levels.primary.put(4, 2);
    let _ = levels.primary.put(21, 3);
    let _ = levels.timing.put(1, 0);
    let _ = levels.timing.put(3, 1);
    levels.count = levels.primary.consecutive();
    levels.visible = levels.count;
    var audit = GemAudit {};
    audit.check_axes(levels, 2);
    check_text(t, audit.reasons, "Unprojected primary levels: 4; Missing playable requirements: 2; Missing playable effect rows: 2; Effect only playable rows: 3");
}

fn test_support_gap(t: Test&) {
    var levels = GemLevels { support: true };
    for n, i in [1, 2, 4] { let _ = levels.primary.put(n, i); }
    let _ = levels.timing.put(1, 0);
    levels.count = levels.primary.consecutive();
    levels.visible = gem_limit(levels.count, levels.support);
    t.equal(levels.visible, 1);
    var audit = GemAudit {};
    audit.check_axes(levels, 0);
    t.equal(audit.items.len, 1);
    t.equal(audit.items[0].check, "unprojected_primary_levels");
    t.is_false(audit.items[0].error);
    t.equal(audit.details[0].key, "levels");
    t.same_items(audit.numbers, [4]);
}

fn test_section_evidence(t: Test&) {
    var client = GemData { "", "", "English" };
    var index = SkillIndex {};
    let s = skill_data(client, index);
    let first = "Deals 10 damage\nKnocks Back";
    let second = "Deals 10 damage\nRadius 2 metres";
    for label, i in ["distinct", "same name", "missing name", "same body", "changed body", "missing source"] {
        t.named(label) {
            var page = SkillPage {};
            page.field("skill_section1_name", if i == 2 { "" } else { "Projectile" });
            page.field("skill_section2_name", if i == 1 { "projectile" } else { "Explosion" });
            page.field("skill_section1_text", if i == 3 { second } else { first });
            page.field("skill_section2_text", if i == 4 { "Deals 10 damage\nRadius 3 metres" } else { second });
            page.sources.push(SectionSource { 0, "Deals 10 damage<br>Knocks Back" });
            if i != 5 { page.sources.push(SectionSource { 1, "Deals 10 damage<br>Radius 2 metres" }); }
            var audit = GemAudit {};
            audit.check_sections(s, GemChoice { 0, 0, 0, 0 }, page, -1);
            t.equal(audit.items.len, if i == 0 { 0 } else { 1 });
            if i != 0 { t.equal(audit.items[0].check, "repeated_section_lines"); }
            if i == 5 {
                t.equal(audit.details[0].key, "lines");
                t.equal(audit.strings.len, 1);
                t.equal(audit.strings[0], "Deals 10 damage");
            }
        };
    }
}

fn test_description_contract(t: Test&) {
    var links = game::Links {};
    let stats = GemField { "skill_section1_text", "Supported Skills have 10% chance to Freeze" };
    var valid = GemAudit {};
    valid.check_description([stats], "");
    valid.check_description([stats, GemField { "gem_description", "One<br>Two" }], links.keywords("One\r\nTwo", false));
    valid.check_description([GemField { "gem_description", "A {{!}} B" }], "A | B");
    t.equal(valid.items.len, 0);
    var empty = GemAudit {};
    empty.check_description([GemField { "skill_section1_name", "Support" }, GemField { "skill_section0_text", "invalid" }], "");
    t.equal(empty.items.len, 1);
    t.equal(empty.items[0].check, "no_description");
    t.is_false(empty.items[0].error);
    var lost = GemAudit {};
    lost.check_description([stats], "Supports any Skill.");
    t.equal(lost.items.len, 1);
    t.equal(lost.items[0].check, "wrong_description");
    t.truth(lost.items[0].error);
    t.truth(lost.failed);
    t.equal(lost.details[0].key, "expected");
    t.equal(lost.details[1].key, "actual");
}

fn test_primary_internal_status(t: Test&) {
    var client = GemData { "", "", "English" };
    var index = SkillIndex {};
    var active = Fake {};
    active.fake_init(8);
    for description, i in ["Trigger a spell", "[DNT-UNUSED] Internal", "[DNT-UNUSED]"] {
        active.fake_row();
        active.fake_text(i, 0, description);
    }
    active.fake_finish();
    let descriptions = game::layout("Description:ref|string", 8);
    client.tables.insert("ActiveSkills", game::open_dat(active.data, descriptions, 8));
    var effects = Fake {};
    effects.fake_init(16);
    for row, i in [0, 1, 2, 0xfefefefe] {
        effects.fake_row();
        effects.fake_ref(i, 0, row);
    }
    effects.fake_finish();
    let refs = game::layout("ActiveSkill:ref|out", 8);
    client.tables.insert("GrantedEffects", game::open_dat(effects.data, refs, 8));
    // Every variant has an internal secondary effect. Only primary text counts.
    var variant = Fake {};
    variant.fake_init(24);
    variant.fake_row();
    variant.fake_ref(0, 0, 1);
    variant.fake_ref(0, 8, variant.payload.len);
    binary::write_u64le(variant.payload, 2);
    binary::write_u64le(variant.payload, 0);
    variant.fake_text(0, 16, "[DNT] Description");
    variant.fake_finish();
    let fields = game::layout("AdditionalGrantedEffects:ref|list|ref|out SupportText:ref|string", 8);
    client.tables.insert("GemEffects", game::open_dat(variant.data, fields, 8));
    let skills = skill_data(client, index);
    let extra, ok = gem_list(skills.variants, 0, "AdditionalGrantedEffects");
    t.truth(ok);
    t.equal(extra.integer(0), 2);
    for effect in [0, 1, 3] {
        var audit = GemAudit {};
        var page = SkillPage {};
        page.field("skill_id", "Normal");
        var levels = GemLevels {};
        audit.check_skill(skills, GemChoice { 0, 0, 0, effect }, levels, page);
        t.equal(audit.internal, if effect == 0 { "" } else { "Primary description marked internal by the client" });
    }
}

fn test_fixed_projection(t: Test&) {
    var data = Fake {};
    data.fake_init(4);
    data.fake_row();
    data.fake_int(0, 0, 58);
    data.fake_finish();
    let fields = game::layout("Level:int", 8);
    let xp = game::open_dat(data.data, fields, 8);
    t.each([0, 2, 14, 16]) { tier =>
        var levels = GemLevels { fixed: 14, count: 1, visible: 1 };
        let _ = levels.primary.put(14, 0);
        let _ = levels.timing.put(14, 0);
        let _ = levels.requirements.put(14, 0);
        var page = SkillPage {};
        page.progression.count = 1;
        page.progression.fixed = 14;
        page.progression.gem_property(page.bytes, 0, "spirit_reservation_flat", "100");
        page.progression.gem_property(page.bytes, 14, "level_requirement", "58");
        t.truth(page.pack());
        var valid = GemAudit {};
        valid.check_axes(levels, tier);
        valid.check_fixed(levels, xp, page.fields);
        t.equal(valid.items.len, 0);
        for &field in page.fields {
            if field.key == "gem_levels" { field.value = "level;field;value\n14;level_requirement;57"; }
        }
        var wrong = GemAudit {};
        wrong.check_fixed(levels, xp, page.fields);
        t.truth(wrong.failed);
        t.equal(wrong.items[0].check, "wrong_progression_value");
        t.equal(wrong.details[0].key, "field");
        for &field in page.fields { if field.key == "gem_fixed_level" { field.value = "1"; } }
        var marker = GemAudit {};
        marker.check_fixed(levels, xp, page.fields);
        t.equal(marker.items[0].check, "wrong_fixed_level");
        for &field in page.fields { if field.key == "gem_fixed_level" { field.value = "14"; } }
        levels.primary = GemAxis {};
        var absent = GemAudit {};
        absent.check_fixed(levels, xp, page.fields);
        t.equal(absent.items[0].check, "missing_fixed_level");
        t.truth(absent.failed);
    };
}

fn test_static_level_fallback(t: Test&) {
    var data = Fake {};
    data.fake_init(60);
    data.fake_row();
    data.fake_row();
    data.fake_ref(1, 0, 1);
    data.fake_ref(1, 8, 8);
    binary::write_u64le(data.payload, 1);
    binary::write_u64le(data.payload, 0);
    data.fake_finish();
    let fields = game::layout("FloatStats:ref|list|ref|out AdditionalStats:ref|list|ref|out AdditionalFlags:ref|list|ref|out BaseMultiplier:int SpellCritChance:int AttackCritChance:int", 8);
    let rows = game::open_dat(data.data, fields, 8);
    t.equal(rows.count, 2);
    for kind, i in ["FixedLevel8", "FixedLevel8", "Normal", "FixedLevel8", "GemProgressionSingleLevel"] {
        var levels = GemLevels {};
        let _ = levels.requirements.put(if i == 4 { 1 } else { 8 }, 0);
        let _ = levels.timing.put(if i == 1 || i == 4 { 1 } else { 8 }, 0);
        let _ = levels.primary.put(if i == 2 { 8 } else { 1 }, if i >= 3 { 1 } else { 0 });
        if i == 4 {
            let _ = levels.timing.put(2, 1);
            let _ = levels.primary.put(2, 1);
        }
        levels.select_fixed(rows, kind);
        t.equal(levels.fixed, [8, 0, 0, 0, 1][i]);
        if i == 0 {
            t.equal(levels.primary.get(8), 0);
            t.equal(levels.primary.get(1), -1);
            t.equal(levels.timing.get(8), 0);
        }
    }
}

fn test_sparse_primary(t: Test&) {
    var levels = GemLevels {};
    let _ = levels.primary.put(8, 0);
    let _ = levels.timing.put(8, 0);
    levels.count = levels.primary.consecutive();
    levels.visible = gem_limit(levels.count, levels.support);
    t.equal(levels.visible, 0);
    var audit = GemAudit {};
    audit.check_axes(levels, 8);
    t.equal(audit.items.len, 2);
    t.is_false(audit.failed);
    t.equal(audit.items[0].check, "unprojected_primary_levels");
    t.equal(audit.details[0].key, "levels");
    t.same_items(audit.numbers, [8]);
    t.equal(audit.items[1].check, "engraving_tier_outside_projection");
    t.equal(audit.details[1].key, "tier");
    match audit.details[1].value {
        Number n => { t.equal(n.value, 8); },
        _ => { t.fail("expected a numeric engraving tier"); },
    }
}
