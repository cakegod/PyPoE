import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import testing from "../../tools/vendor/goose-test/testing";

fn check_text<T>(t: T&, actual: u8[:], wanted: u8[:], file: u8[:] = src_file(), line: i64 = src_line()) {
    t.equal(actual, wanted, file, line);
}

fn display(groups: SkillSections&, order: i64[:]) -> u8[>..] {
    var sorted: i64[>..] = [];
    groups.display_order(order, sorted);
    var out: u8[>..] = [];
    for i in sorted { gem_comma(out, groups.items[i].text); }
    return out;
}

fn test_action_levels(t: Test&) {
    var gaps = SkillPage {};
    var axis = GemAxis {};
    axis.put(3, 0); axis.put(1, 1);
    let keys = action_levels(gaps, 7, axis, 1);
    t.equal(keys.len, 2);
    t.equal(keys[0], 1);
    t.equal(keys[1], 3);
    t.equal(gaps.gaps.len, 1);
    t.equal(gaps.gaps[0].level, 2);
    t.equal(gaps.gaps[0].owner, 7);
    var fixed = GemAxis {};
    fixed.put(21, 0); fixed.put(8, 1);
    let own = action_levels(gaps, 8, fixed, 1);
    t.equal(own.len, 1);
    t.equal(own[0], 8);
    t.equal(gaps.gaps.len, 1);
    let clipped = action_levels(gaps, 7, axis, 3);
    t.equal(clipped.len, 1);
    t.equal(clipped[0], 3);
}

fn test_display_order(t: Test&) {
    var sections = SkillSections {};
    sections.add("", "Ammunition"); sections.finish_group();
    sections.add("", "Projectile"); sections.add("", "Explosion"); sections.finish_group();
    sections.finish_group();
    sections.add("", "Charge"); sections.finish_group();
    check_text(t, display(sections, [1, 2, 3, 0]), "Projectile, Explosion, Charge, Ammunition");
    check_text(t, display(sections, [1]), "Projectile, Explosion, Ammunition, Charge");
    let original = "Ammunition, Projectile, Explosion, Charge";
    check_text(t, display(sections, []), original);
    check_text(t, display(sections, [-1]), original);
    check_text(t, display(sections, [1, 1]), original);
    check_text(t, display(sections, [4]), original);
    var lightning = SkillSections {};
    for text in ["Support", "Summon", "Attack", "Summon", "Spell"] { lightning.add("", text); lightning.finish_group(); }
    check_text(t, display(lightning, [0, 1, 2, 4]), "Support, Summon, Attack, Spell");
}

fn test_section_labels_and_body(t: Test&) {
    for name in ["Bolt (<<support_context_spell>>)", "Bolt(<<support_context_spell>>)", "Bolt ([Matching|S])"] {
        check_text(t, section_label(name, "Sort", ""), "Bolt (Sort)");
    }
    check_text(t, section_label("<<support_context_attack>>", "Sort", ""), "<<support_context_attack>>");
    check_text(t, section_label("<<new_context>>", "Sort", ""), "<<new_context>>");
    check_text(t, section_name("Pulse", "Bolt ([Matching|A])"), "Pulse ([Matching|A])");
    check_text(t, section_name("Pulse ([Matching|S])", "Bolt ([Matching|A])"), "Pulse ([Matching|S])");
    t.equal(weapon_stat("main_hand_weapon_minimum_physical_damage"), true);
    t.equal(weapon_stat("base_number_of_projectiles"), true);
    t.equal(weapon_stat("damage"), false);
    check_text(t, skill_span(9500, 12500, 100), "(95-125)");
    check_text(t, skill_span(6000, 6000, 100), "60");
    var page = SkillPage {};
    page.summary.append("Cone<br>Damage");
    page.progression.rows.push(GemRow { "gem_stats", 0, 1, "base_number_of_projectiles", "1" });
    check_text(t, primary_body(page, "Volley", "English", "Level hint"), "Level hint<br>Cone<br>Fires 1 [Projectile]<br>Damage");
    check_text(t, primary_body(page, "Volley", "French", ""), "Cone<br>Damage");
    var hidden = SkillPage {};
    hidden.summary.append("[DNT-UNUSED] Trigger");
    check_text(t, primary_body(hidden, "SupportManaFlareTwoPlayer", "English", ""), "Trigger");
    check_text(t, primary_body(hidden, "Other", "English", ""), "[DNT-UNUSED] Trigger");
}
