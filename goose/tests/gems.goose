// Native contracts for PoE 2 gem selection helpers and uncut Item infoboxes.
import std;
import binary;
import dictionary;
import os;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

fn expect_text(actual: u8[:], expected: u8[:]) {
    if actual != expected { print("got: [", actual, "]"); abort(str("expected [", expected, "]")); }
}

root struct Fake { data: u8[>..] = [], payload: u8[>..] = [], width: i64 = 0, count: i64 = 0 }

fn fake_init(f: Fake&, width: i64) {
    f.data.clear(); f.payload.clear(); f.count = 0; f.width = width;
    binary::write_u32le(f.data, 0);
    for i in 8 { f.payload.push(0xBB); }
}

fn fake_row(f: Fake&) {
    for i in f.width { f.data.push(0); }
    f.count++;
}

fn put_u64(data: u8[:], at: i64, value: i64) {
    var v = value as u64;
    for j in 8 { data[at + j] = (v & 0xff) as u8; v >>= 8; }
}

fn put_u32(data: u8[:], at: i64, value: i64) {
    var v = value as! u64;
    for j in 4 { data[at + j] = (v & 0xff) as u8; v >>= 8; }
}

fn fake_text(f: Fake&, row: i64, offset: i64, text: u8[:]) {
    let off = f.payload.len;
    each_utf8(text) { cp => binary::write_u16le(f.payload, cp as u16); };
    for j in 4 { f.payload.push(0); }
    put_u64(f.data[..], 4 + row * f.width + offset, off);
}

fn fake_ref(f: Fake&, row: i64, offset: i64, value: i64) {
    put_u64(f.data[..], 4 + row * f.width + offset, value);
}

fn fake_int(f: Fake&, row: i64, offset: i64, value: i64) {
    put_u32(f.data[..], 4 + row * f.width + offset, value);
}

fn fake_finish(f: Fake&) {
    put_u32(f.data[..], 0, f.count);
    f.data.append(f.payload);
}

fn col_text(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "ref|string", offset, 8, 8, game::Kind.Text, false };
}
fn col_ref(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "ref|out", offset, 8, 8, game::Kind.Ref, false };
}
fn col_int(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "int", offset, 4, 4, game::Kind.Signed, false };
}
fn col_list(name: const u8[:], offset: i64) -> game::Column {
    return game::Column { name, "ref|list|ref|out", offset, 16, 8, game::Kind.Ref, true };
}

fn write_it(path: u8[:], text: u8[:]) {
    var data: u8[>..] = [];
    data.push(0xff); data.push(0xfe);
    each_utf8(text) { cp => binary::write_u16le(data, cp as u16); };
    if !write_file(path, data) { abort(str("write ", path)); }
}

fn hit_properties() {
    var rows = Fake {};
    fake_init(rows, 12);
    for n, i in [1, 20, 8, 1] {
        fake_row(rows);
        fake_int(rows, i, 0, n);
        fake_int(rows, i, 4, [900, 0, 0, -200][i]);
        fake_int(rows, i, 8, [-6000, 4500, 0, 0][i]);
    }
    fake_finish(rows);
    let columns = [col_int("GemLevel", 0), col_int("SpellCritChance", 4), col_int("BaseMultiplier", 8)];
    var timing = Fake {};
    fake_init(timing, 16);
    for n, i in [20, 1, 8] {
        fake_row(timing);
        fake_int(timing, i, 0, n);
        fake_int(timing, i, 4, [150, 150, 200][i]);
        fake_int(timing, i, 8, [4, 3, 1][i]);
        fake_int(timing, i, 12, [100, 100, 200][i]);
    }
    fake_finish(timing);
    let fields = [col_int("Level", 0), col_int("Cooldown", 4), col_int("StoredUses", 8), col_int("CostMultiplier", 12)];
    var client = GemData { "", "", "English" };
    client.tables.insert("GrantedEffectsPerLevel", game::open_dat(timing.data, fields, 8));
    client.tables.insert("GrantedEffectStatSetsPerLevel", game::open_dat(rows.data, columns, 8));
    var index = SkillIndex {};
    index.timings.init(1, 3);
    for i in 3 { index.timings.add(0, i); }
    client.strings.insert("Level", "Level");
    client.strings.insert("ItemDisplaySkillGemLevelWillCopyGemLevelFromParent", "Scales with socketed gem");
    client.strings.insert("ItemDisplaySkillGemCriticalStrikeChance", "Critical Hit Chance");
    client.strings.insert("ItemDisplaySkillGemCooldownTime", "Cooldown Time");
    client.strings.insert("ItemDisplaySkillGemCooldownValueCount", "{0}s ({1} uses)");
    client.strings.insert("ItemDisplaySkillGemCooldownValue", "{0}s");
    client.strings.insert("ItemDisplaySkillGemCostMultiplier", "Cost Multiplier");
    client.strings.insert("ItemDisplaySkillGemCastTime", "Cast Time");
    client.strings.insert("ItemDisplaySkillGemUseTime", "Use Time");
    client.strings.insert("ItemDisplaySkillGemCastTimeValue", "{0}s");
    client.strings.insert("ItemDisplaySkillGemAttackDamageEffectiveness", "Attack Damage");
    client.strings.insert("PercentageOfBase", "{0}% of base");
    client.strings.insert("SkillIsInstant", "Instant");
    let s = skill_data(client, index);
    var out: u8[>..] = [];
    var err: u8[>..] = [];
    effect_properties(s, 0, [0, 1], out, err);
    expect_text(out, "Cooldown Time: 0.15s ((3-4) uses)");
    var mult: u8[>..] = [];
    effect_properties(s, 0, [2], mult, err);
    expect_text(mult, "Cost Multiplier: 200%<br>Cooldown Time: 0.2s");
    var copied: u8[>..] = [];
    effect_properties(s, 0, [0, 1], copied, err, false, true);
    expect_text(copied, "Level: (1-20)<br>Scales with socketed gem<br>Cooldown Time: 0.15s ((3-4) uses)");
    var crit: u8[>..] = [];
    section_hit(s, [3], [0], false, crit);
    expect_text(crit, "Critical Hit Chance: 7%");
    var absent: u8[>..] = [];
    section_hit(s, [3], [-1], false, absent);
    expect_text(absent, "");
    var timing_text: u8[>..] = [];
    skill_property_time(s, 750, SkillKinds { spell: true }, timing_text);
    skill_property_time(s, 0, SkillKinds { warcry: true }, timing_text);
    skill_property_time(s, 750, SkillKinds { attack: true }, timing_text);
    expect_text(timing_text, "Cast Time: 0.75s<br>Use Time: Instant");
    skill_attack(s, -1, -1, 0, 1, copied);
    expect_text(copied, "Level: (1-20)<br>Scales with socketed gem<br>Cooldown Time: 0.15s ((3-4) uses)<br>Attack Damage: (40-145)% of base");
    expect_text(cost_span(300, 600, 60), "(5-10)");
    expect_text(cost_span(1, 2, 60), "(0.02-0.03)");
    if err.len > 0 { abort(err); }
}

fn support_tiers() {
    var base = Fake {}; fake_init(base, 4);
    var classes = Fake {}; fake_init(classes, 8);
    var tiers = Fake {}; fake_init(tiers, 20);
    for name, i in ["UncutSkillGemStackable", "UncutSupportGemStackable"] { fake_row(classes); fake_text(classes, i, 0, name); }
    for level, i in [1, 9, 33, 45] {
        fake_row(base); fake_int(base, i, 0, level);
        fake_row(tiers); fake_int(tiers, i, 0, [1, 3, 3, 4][i]);
        fake_ref(tiers, i, 4, if level == 9 { 0 } else { 1 });
        fake_ref(tiers, i, 12, i);
    }
    fake_finish(base); fake_finish(classes); fake_finish(tiers);
    let b = [col_int("DropLevel", 0)];
    let c = [col_text("Id", 0)];
    let t = [col_int("Tier", 0), col_ref("ItemClass", 4), col_ref("BaseItemTypes", 12)];
    var data = GemData { "", "", "English" };
    data.tables.insert("BaseItemTypes", game::open_dat(base.data, b, 8));
    data.tables.insert("ItemClasses", game::open_dat(classes.data, c, 8));
    if support_item_level(data, 3) != 0 { abort("missing tier ladder"); }
    data.tables.insert("UncutGemTiers", game::open_dat(tiers.data, t, 8));
    for level, tier in [0, 0, 0, 33, 45, 0] {
        if support_item_level(data, tier) != level { abort("support unlock"); }
    }
}

fn main() {
    support_tiers();
    hit_properties();
    expect_text(gem_fold("ÉPÉE Straße", 0), "épée strasse");
    expect_text(gem_name("Bound Gem: {0}  "), "Bound Gem");
    expect_text(gem_name("Plain Name"), "Plain Name");
    expect_text(gem_qualified("Uncut Skill Gem (Level 1)", "Metadata/Items/Gems/SkillGemUncut1"), "Uncut Skill Gem (Level 1) (Uncut 1)");
    expect_text(gem_qualified("Uncut Skill Gem (Level 1)", "Metadata/Items/Gems/SkillGemUncutQuest1"), "Uncut Skill Gem (Level 1) (Uncut Quest 1)");
    let folded = gem_fold("Uncut Skill Gem (Level 1) (Uncut 1)", 0);
    if !gem_name_matches(folded, "Uncut Skill Gem (Level 1)", "Metadata/Items/Gems/SkillGemUncut1") { abort("qualified match"); }
    if gem_name_matches(folded, "Uncut Skill Gem (Level 1)", "Metadata/Items/Gems/SkillGemUncutQuest1") { abort("qualified mismatch"); }
    expect_text(gem_repr("Épée"), "'Épée'");
    expect_text(gem_repr("it's"), "\"it's\"");
    expect_text(gem_repr("a\nb"), "'a\\nb'");
    if gem_similarity("abc", "abc") != 1.0 || gem_similarity("abc", "xyz") != 0.0 { abort("similarity"); }
    let candidates = ["Uncut Skill Gem (Level 1)", "Uncut Skill Gem (Level 9)", "Fireball"];
    expect_text(gem_suggestion(candidates[..], "Uncut Skill Gem"), " Did you mean Uncut Skill Gem (Level 9)?");
    expect_text(gem_suggestion(candidates[..], "Firebal"), " Did you mean Fireball?");
    expect_text(gem_suggestion(candidates[..], "zzzz"), "");

    var fields: GemField[>..] = [];
    fields.push(GemField { key: "help_text", value: "Help|Text" });
    fields.push(GemField { key: "name", value: "Name" });
    fields.push(GemField { key: "gem_format", value: "1" });
    fields.push(GemField { key: "class_id", value: "UncutSkillGemStackable" });
    fields.push(GemField { key: "rarity_id", value: "normal" });
    fields.push(GemField { key: "metadata_id", value: "Metadata/Items/Gems/SkillGemUncut1" });
    fields.push(GemField { key: "size_y", value: "1" });
    fields.push(GemField { key: "size_x", value: "1" });
    fields.push(GemField { key: "tags", value: "default" });
    fields.push(GemField { key: "drop_level", value: "1" });
    fields.push(GemField { key: "description", value: "[[Link|Text]]" });
    expect_text(gem_format_fields(fields[..]),
        "{{Item\n|gem_format = 1\n|name = Name\n|class_id = UncutSkillGemStackable\n|rarity_id = normal\n|metadata_id = Metadata/Items/Gems/SkillGemUncut1\n|size_x = 1\n|size_y = 1\n|tags = default\n|drop_level = 1\n|description = [[Link|Text]]\n|help_text = Help{{!}}Text\n}}");
    var mechanics: GemField[>..] = [];
    mechanics.push(GemField { key: "gem_level_text", value: "x" });
    mechanics.push(GemField { key: "gem_static", value: "x" });
    mechanics.push(GemField { key: "quality_type1_stat_text", value: "x" });
    mechanics.push(GemField { key: "skill_section2_text", value: "x" });
    mechanics.push(GemField { key: "skill_section1_name", value: "x" });
    mechanics.push(GemField { key: "unknown_field", value: "x" });
    expect_text(gem_format_fields(mechanics[..]),
        "{{Item\n|unknown_field = x\n|skill_section1_name = x\n|skill_section2_text =\nx\n|quality_type1_stat_text =\nx\n|gem_static =\nx\n|gem_level_text =\nx\n}}");

    let mixed = [
        GemField { "name", "Real" },
        GemField { "gem_level_text", "\nlevel; text\n1; [[Cold|Ice]] |name=Fake {{Bonus|1}}; literal" },
        GemField { "gem_quality_stats", "quality_type; slot; value; stat_id\n1; 1; -250; negative_+%" },
        GemField { "quality_type1_stat_text", "First<br>[[Second|2]]" },
        GemField { "gem_levels", "level; level_requirement; cost_amounts\n1; ; 0\n10; 36; 15" },
        GemField { "flavour_text", "First line.\n\nSecond paragraph." },
    ];
    expect_text(gem_format_fields(mixed[..]),
        "{{Item\n|name = Real\n|quality_type1_stat_text =\nFirst<br>\n[[Second|2]]\n|gem_quality_stats =\nquality_type ; slot ; value ; stat_id\n1            ; 1    ; -250  ; negative_+%\n|gem_levels =\nlevel ; level_requirement ; cost_amounts\n1     ;                   ; 0\n10    ; 36                ; 15\n|gem_level_text =\nlevel ; text\n1     ; [[Cold|Ice]] {{!}}name=Fake {{Bonus|1}}; literal\n|flavour_text = First line.\n\nSecond paragraph.\n}}");
    let paragraph = [GemField { "tags", "quest_item, default" }, GemField { "flavour_text", "First line.\n\nSecond paragraph." }];
    expect_text(gem_format_fields(paragraph[..]), "{{Item\n|tags = quest_item, default\n|flavour_text = First line.\n\nSecond paragraph.\n}}");

    let tmp = ".cache/goose/tmp-gems";
    if !is_dir(tmp) { make_dir(tmp); }
    if !is_dir(str(tmp, "/Metadata")) { make_dir(str(tmp, "/Metadata")); }
    if !is_dir(str(tmp, "/Metadata/Items")) { make_dir(str(tmp, "/Metadata/Items")); }
    if !is_dir(str(tmp, "/Metadata/Items/Gems")) { make_dir(str(tmp, "/Metadata/Items/Gems")); }
    if !is_dir(str(tmp, "/Metadata/Items/QuestItems")) { make_dir(str(tmp, "/Metadata/Items/QuestItems")); }
    let base_it = str(tmp, "/Metadata/Items/Item.it");
    let uncut_it = str(tmp, "/Metadata/Items/Gems/AbstractUncutGem.it");
    let quest_base_it = str(tmp, "/Metadata/Items/QuestItems/AbstractQuestItem.it");
    let quest_it = str(tmp, "/Metadata/Items/Gems/SkillGemUncutQuest1.it");
    write_it(base_it, "version 3\r\n\r\nBase\r\n{\r\n\ttag = \"default\"\r\n}\r\n");
    write_it(uncut_it, "version 3\r\nabstract\r\nextends \"Metadata/Items/Item\"\r\n\r\nUsable\r\n{\r\n}\r\n");
    write_it(quest_base_it, "version 3\r\nextends \"Metadata/Items/Item\"\r\n\r\nBase\r\n{\r\n\ttag = \"quest_item\"\r\n}\r\n");
    write_it(quest_it, "version 3\r\nextends \"Metadata/Items/QuestItems/AbstractQuestItem\"\r\n\r\nUsable\r\n{\r\n}\r\n");

    var base_f = Fake {}; fake_init(base_f, 68);
    fake_row(base_f); fake_row(base_f);
    fake_text(base_f, 0, 0, "Metadata/Items/Gems/SkillGemUncut1");
    fake_ref(base_f, 0, 8, 0);
    fake_int(base_f, 0, 16, 1); fake_int(base_f, 0, 20, 1);
    fake_text(base_f, 0, 24, "Uncut Skill Gem (Level 1)");
    fake_text(base_f, 0, 32, "Metadata/Items/Gems/AbstractUncutGem");
    fake_int(base_f, 0, 40, 1);
    fake_text(base_f, 1, 0, "Metadata/Items/Gems/SkillGemUncutQuest1");
    fake_ref(base_f, 1, 8, 0);
    fake_int(base_f, 1, 16, 1); fake_int(base_f, 1, 20, 1);
    fake_text(base_f, 1, 24, "Uncut Skill Gem (Level 1)");
    fake_text(base_f, 1, 32, "Metadata/Items/Gems/AbstractUncutGem");
    fake_int(base_f, 1, 40, 1);
    fake_finish(base_f);
    var base_cols: game::Column[>..] = [
        col_text("Id", 0), col_ref("ItemClass", 8), col_int("Width", 16), col_int("Height", 20),
        col_text("Name", 24), col_text("InheritsFrom", 32), col_int("DropLevel", 40),
        col_ref("FlavourText", 44), col_list("Tags", 52),
    ];
    let base_tbl = game::Table { base_f.data[..], base_cols[..], 8, base_f.count, base_f.width, 4 + base_f.count * base_f.width };

    var cls_f = Fake {}; fake_init(cls_f, 8);
    fake_row(cls_f);
    fake_text(cls_f, 0, 0, "UncutSkillGemStackable");
    fake_finish(cls_f);
    var cls_cols: game::Column[>..] = [col_text("Id", 0)];
    let cls_tbl = game::Table { cls_f.data[..], cls_cols[..], 8, cls_f.count, cls_f.width, 4 + cls_f.count * cls_f.width };

    var cs_f = Fake {}; fake_init(cs_f, 16);
    for i in 3 { fake_row(cs_f); }
    fake_text(cs_f, 0, 0, "ItemDescriptionUncutSkillGem"); fake_text(cs_f, 0, 8, "Right Click to engrave a Skill Gem.");
    fake_text(cs_f, 1, 0, "SkillGemBlueText"); fake_text(cs_f, 1, 8, "Creates a Skill Gem or Level an existing gem to level {0}");
    fake_text(cs_f, 2, 0, "SkillGemBlueTextNoLevel"); fake_text(cs_f, 2, 8, "Creates a Skill Gem");
    fake_finish(cs_f);
    var cs_cols: game::Column[>..] = [col_text("Id", 0), col_text("Text", 8)];
    let cs_tbl = game::Table { cs_f.data[..], cs_cols[..], 8, cs_f.count, cs_f.width, 4 + cs_f.count * cs_f.width };

    var tags_f = Fake {}; fake_init(tags_f, 8);
    fake_row(tags_f); fake_row(tags_f);
    fake_text(tags_f, 0, 0, "default"); fake_text(tags_f, 1, 0, "quest_item");
    fake_finish(tags_f);
    var tags_cols: game::Column[>..] = [col_text("Id", 0)];
    let tags_tbl = game::Table { tags_f.data[..], tags_cols[..], 8, tags_f.count, tags_f.width, 4 + tags_f.count * tags_f.width };

    var flav_f = Fake {}; fake_init(flav_f, 8);
    fake_finish(flav_f);
    let flav_tbl = game::Table { flav_f.data[..], tags_cols[..], 8, flav_f.count, flav_f.width, 4 + flav_f.count * flav_f.width };

    var d = GemData { tmp, "1.0.0.5.2", "English", [], [], dictionary<const u8[:], game::Table> {} };
    d.tables.insert("BaseItemTypes", base_tbl);
    d.tables.insert("ItemClasses", cls_tbl);
    d.tables.insert("ClientStrings", cs_tbl);
    d.tables.insert("Tags", tags_tbl);
    d.tables.insert("FlavourText", flav_tbl);
    var idx = storage::Index {};
    var uncut = SkillPage {};
    if !uncut_page(d, idx, 0, uncut) { abort(uncut.error); }
    expect_text(gem_format_fields(uncut.fields), "{{Item\n|gem_format = 1\n|name = Uncut Skill Gem (Level 1)\n|class_id = UncutSkillGemStackable\n|rarity_id = normal\n|metadata_id = Metadata/Items/Gems/SkillGemUncut1\n|size_x = 1\n|size_y = 1\n|tags = default\n|drop_level = 1\n|description = Creates a Skill Gem or Level an existing gem to level #\n|help_text = Right Click to engrave a Skill Gem.\n}}");
    var quest = SkillPage {};
    if !uncut_page(d, idx, 1, quest) { abort(quest.error); }
    if !d.strings.contains("ItemDescriptionUncutSkillGem") || !d.strings.contains("SkillGemBlueTextNoLevel") { abort("shared client strings"); }
    expect_text(gem_format_fields(quest.fields), "{{Item\n|gem_format = 1\n|name = Uncut Skill Gem (Level 1)\n|class_id = UncutSkillGemStackable\n|rarity_id = normal\n|metadata_id = Metadata/Items/Gems/SkillGemUncutQuest1\n|size_x = 1\n|size_y = 1\n|tags = quest_item, default\n|drop_level = 1\n|description = Creates a Skill Gem\n|help_text = Right Click to engrave a Skill Gem.\n}}");
    delete_file(base_it); delete_file(uncut_it); delete_file(quest_base_it); delete_file(quest_it);
    print("Validated native gem selection helpers and uncut infoboxes");
}
