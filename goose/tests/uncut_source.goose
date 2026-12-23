import std;
import os;
import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import gems.source_archive;
import testing from "../../tools/vendor/goose-test/testing";

fn separator(out: u8[>..]&) { for i in 8 { out.push(0xbb); } }

fn text_value(out: u8[>..]&, value: u8[:]) {
    each_utf8(value) { c => binary::write_u16le(out, c as u16); };
    binary::write_u32le(out, 0);
}

fn independent<T>(t: T&) {
    var base: u8[>..] = [];
    binary::write_u32le(base, 1);
    for value in [8, 0, 36] { binary::write_u64le(base, value as u64); }
    binary::write_i32le(base, -16843010);
    base.push(1);
    binary::write_u32le(base, 4294967294);
    for value in [2, 46] { binary::write_u64le(base, value as u64); }
    separator(base);
    base.text_value("Metadata/Gem");
    base.text_value("Gém");
    binary::write_u64le(base, 9); binary::write_u64le(base, 0xfefefefefefefefe);

    var classes: u8[>..] = [];
    binary::write_u32le(classes, 1);
    binary::write_u64le(classes, 8);
    separator(classes);
    classes.text_value("UncutSkillGemStackable");

    var skills: u8[>..] = [];
    binary::write_u32le(skills, 0); separator(skills);
    var related: u8[>..] = [];
    binary::write_u32le(related, 1); binary::write_u64le(related, 0); separator(related);
    let bcols = game::layout("Id:ref|string ItemClass:ref|generic Name:ref|string DropLevel:int Flag:bool HASH32:uint Tags:ref|list|ref|generic", 8);
    let ccols = game::layout("Id:ref|string", 8);
    let scols = game::layout("BaseItemType:ref|generic", 8);
    var gem = GemData { "", "", "English" };
    gem.tables.insert("BaseItemTypes", game::open_dat(base, bcols, 8));
    gem.tables.insert("ItemClasses", game::open_dat(classes, ccols, 8));
    gem.tables.insert("SkillGems", game::open_dat(skills, scols, 8));
    var err: u8[>..] = [];
    var index = storage::Index {};
    var plan = GemTablePlan { index };
    var skills_index = SkillIndex {};
    var archive = GemArchive {};
    let captured = capture_source(ArchiveReader { plan, gem, archive, skills_index, err }, 0);
    if !captured { t.fail(err); }
    t.truth(captured);
    let shape = archive.rows.len == 1 && archive.variants.len == 0 && archive.diagnostics.len == 0;
    if !shape { t.fail("uncut source shape"); }
    t.truth(shape);
    let item .= archive.rows[0];
    let ref_ok = item.ref.table.name == "BaseItemTypes" && item.ref.row == 0 && item.links.len == 1;
    if !ref_ok { t.fail("item reference"); }
    t.truth(ref_ok);
    let cls .= item.links[0];
    let class_ok = cls.name == "ItemClass" && cls.target.name == "ItemClasses" && cls.values.integer(0) == 0;
    if !class_ok { t.fail("item class reference"); }
    t.truth(class_ok);
    let table .= item.ref.table.data;
    let tags, valid = gem_list(table, 0, "Tags");
    let tags_ok = valid && tags.count == 2 && tags.integer(0) == 9 && tags.missing(1);
    if !tags_ok { t.fail("unfollowed raw list"); }
    t.truth(tags_ok);
    let values_ok = gem_text(table, 0, "Name") == "Gém" && gem_int(table, 0, "HASH32") == 4294967294 && gem_int(table, 0, "Flag") == 1;
    if !values_ok { t.fail("raw DAT values"); }
    t.truth(values_ok);
    let drop = table.cells(0, table.column("DropLevel"));
    let missing_ok = drop.missing(0);
    if !missing_ok { t.fail("missing raw value"); }
    t.truth(missing_ok);
    gem.tables.insert("SkillGems", game::open_dat(related, scols, 8));
    var more = GemArchive {};
    let accepted = capture_source(ArchiveReader { plan, gem, more, skills_index, err }, 0);
    let partial_ok = !accepted && err.len > 0;
    if !partial_ok { t.fail("accepted a partial archive"); }
    t.truth(partial_ok);
}

fn test_independent_source(t: Test&) {
    independent(t);
}

fn check_client<T>(t: T&, root: u8[:], id: u8[:], records: i64, commands: i64, diagnostics: i64) {
    var index = storage::Index {};
    var plan = GemTablePlan { index };
    var gem = GemData { root, "1.0.0.5.3", "English" };
    var err:     u8[>..]        = [];
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    let setup = plan.gem_catalogue(gem, err, true) && select_gems(gem, id, "", choices, skipped, err, true);
    if !setup { t.fail(err); }
    t.truth(setup);
    var skills_index = SkillIndex {};
    var archive = GemArchive {};
    let captured = capture_source(ArchiveReader { plan, gem, archive, skills_index, err }, choices[0].base);
    if !captured { t.fail(err); }
    t.truth(captured);
    let shape = archive.rows.len == records && archive.commands.len == commands && archive.diagnostics.len == diagnostics;
    if !shape { t.fail(str(id, ": expected ", records, " rows, ", commands, " commands, ", diagnostics, " diagnostics; got ", archive.rows.len, ", ", archive.commands.len, ", ", archive.diagnostics.len)); }
    t.truth(shape);
    let unrelated = gem.tables.contains("Projectiles") || gem.tables.contains("MonsterVarieties");
    if unrelated { t.fail("unrelated tables retained"); }
    t.truth(!unrelated);
}

fn test_external_client(t: Test&) {
    var roots: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 {
        t.skip("set PYPOE_TEST_POE2_CLIENT to newline-separated PoE 2 client directories to run external root checks");
    }
    var count = 0;
    for line in split(roots, '\n') {
        let root = trim(line);
        if root.len == 0 { continue; }
        check_client(t, root, "Metadata/Items/Gems/SkillGemUncut1", 1, 0, 0);
        check_client(t, root, "Metadata/Items/Gems/SkillGemIceNova", 151, 0, 1);
        check_client(t, root, "Metadata/Items/Gems/SkillGemSkeletalFrostMage", 235, 1, 4);
        check_client(t, root, "Metadata/Items/Gem/SupportGemAbidingHex", 11, 0, 0);
        check_client(t, root, "Metadata/Items/Gem/SkillGemHydra", 14, 0, 2);
        count++;
    }
    if count == 0 { t.skip("no root paths in PYPOE_TEST_POE2_CLIENT"); }
}
