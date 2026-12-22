import std;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn expect(actual: u8[:], wanted: u8[:]) {
    if actual != wanted { print(actual); abort(wanted); }
}

fn display(groups: SkillSections&, order: i64[:]) -> u8[>..] {
    var sorted: i64[>..] = [];
    groups.display_order(order, sorted);
    var out: u8[>..] = [];
    for i in sorted { gem_comma(out, groups.items[i].text); }
    return out;
}

fn main() {
    var gaps = SkillPage {};
    var axis = GemAxis {};
    axis.put(3, 0); axis.put(1, 1);
    let keys = action_levels(gaps, 7, axis, 1);
    if keys.len != 2 || keys[0] != 1 || keys[1] != 3 || gaps.gaps.len != 1 || gaps.gaps[0].level != 2 || gaps.gaps[0].owner != 7 { abort("missing intermediate action level"); }
    var fixed = GemAxis {};
    fixed.put(21, 0); fixed.put(8, 1);
    let own = action_levels(gaps, 8, fixed, 1);
    if own.len != 1 || own[0] != 8 || gaps.gaps.len != 1 { abort("independent action level"); }
    let clipped = action_levels(gaps, 7, axis, 3);
    if clipped.len != 1 || clipped[0] != 3 { abort("visible minimum"); }
    var sections = SkillSections {};
    sections.add("", "Ammunition"); sections.finish_group();
    sections.add("", "Projectile"); sections.add("", "Explosion"); sections.finish_group();
    sections.finish_group();
    sections.add("", "Charge"); sections.finish_group();
    expect(display(sections, [1, 2, 3, 0]), "Projectile, Explosion, Charge, Ammunition");
    expect(display(sections, [1]), "Projectile, Explosion, Ammunition, Charge");
    let original = "Ammunition, Projectile, Explosion, Charge";
    expect(display(sections, []), original);
    expect(display(sections, [-1]), original);
    expect(display(sections, [1, 1]), original);
    expect(display(sections, [4]), original);
    var lightning = SkillSections {};
    for text in ["Support", "Summon", "Attack", "Summon", "Spell"] { lightning.add("", text); lightning.finish_group(); }
    expect(display(lightning, [0, 1, 2, 4]), "Support, Summon, Attack, Spell");
    for name in ["Bolt (<<support_context_spell>>)", "Bolt(<<support_context_spell>>)", "Bolt ([Matching|S])"] {
        expect(section_label(name, "Sort", ""), "Bolt (Sort)");
    }
    expect(section_label("<<support_context_attack>>", "Sort", ""), "<<support_context_attack>>");
    expect(section_label("<<new_context>>", "Sort", ""), "<<new_context>>");
    expect(section_name("Pulse", "Bolt ([Matching|A])"), "Pulse ([Matching|A])");
    expect(section_name("Pulse ([Matching|S])", "Bolt ([Matching|A])"), "Pulse ([Matching|S])");
    if !weapon_stat("main_hand_weapon_minimum_physical_damage") || !weapon_stat("base_number_of_projectiles") || weapon_stat("damage") { abort("hit inheritance"); }
    expect(skill_span(9500, 12500, 100), "(95-125)");
    expect(skill_span(6000, 6000, 100), "60");
    var page = SkillPage {};
    page.summary.append("Cone<br>Damage");
    page.progression.rows.push(GemRow { "gem_stats", 0, 1, "base_number_of_projectiles", "1" });
    expect(primary_body(page, "Volley", "English", "Level hint"), "Level hint<br>Cone<br>Fires 1 [Projectile]<br>Damage");
    expect(primary_body(page, "Volley", "French", ""), "Cone<br>Damage");
    var hidden = SkillPage {};
    hidden.summary.append("[DNT-UNUSED] Trigger");
    expect(primary_body(hidden, "SupportManaFlareTwoPlayer", "English", ""), "Trigger");
    expect(primary_body(hidden, "Other", "English", ""), "[DNT-UNUSED] Trigger");
}
