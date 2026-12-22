import std;
import os;
import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import gems.source_archive;

fn separator(out: u8[>..]&) { for i in 8 { out.push(0xbb); } }

fn text_value(out: u8[>..]&, value: u8[:]) {
    each_utf8(value) { c => binary::write_u16le(out, c as u16); };
    binary::write_u32le(out, 0);
}

fn independent() {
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
    if !capture_source(ArchiveReader { plan, gem, archive, skills_index, err }, 0) { abort(err); }
    if archive.rows.len != 1 || archive.variants.len != 0 || archive.diagnostics.len != 0 { abort("uncut source shape"); }
    let item .= archive.rows[0];
    if item.ref.table.name != "BaseItemTypes" || item.ref.row != 0 || item.links.len != 1 { abort("item reference"); }
    let cls .= item.links[0];
    if cls.name != "ItemClass" || cls.target.name != "ItemClasses" || cls.values.integer(0) != 0 { abort("item class reference"); }
    let t .= item.ref.table.data;
    let tags, valid = gem_list(t, 0, "Tags");
    if !valid || tags.count != 2 || tags.integer(0) != 9 || !tags.missing(1) { abort("unfollowed raw list"); }
    if gem_text(t, 0, "Name") != "Gém" || gem_int(t, 0, "HASH32") != 4294967294 || gem_int(t, 0, "Flag") != 1 { abort("raw DAT values"); }
    let drop = t.cells(0, t.column("DropLevel"));
    if !drop.missing(0) { abort("missing raw value"); }
    gem.tables.insert("SkillGems", game::open_dat(related, scols, 8));
    var more = GemArchive {};
    if capture_source(ArchiveReader { plan, gem, more, skills_index, err }, 0) || err.len == 0 { abort("accepted a partial archive"); }
}

fn check_client(root: u8[:], id: u8[:], records: i64, commands: i64, diagnostics: i64) {
    var index = storage::Index {};
    var plan = GemTablePlan { index };
    var gem = GemData { root, "1.0.0.5.3", "English" };
    var err:     u8[>..]        = [];
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    if !plan.gem_catalogue(gem, err, true) || !select_gems(gem, id, "", choices, skipped, err, true) { abort(err); }
    var skills_index = SkillIndex {};
    var archive = GemArchive {};
    if !capture_source(ArchiveReader { plan, gem, archive, skills_index, err }, choices[0].base) { abort(err); }
    if archive.rows.len != records || archive.commands.len != commands || archive.diagnostics.len != diagnostics {
        print(archive.rows.len, " rows, ", archive.commands.len, " commands, ", archive.diagnostics.len, " diagnostics");
        abort(id);
    }
    if gem.tables.contains("Projectiles") || gem.tables.contains("MonsterVarieties") { abort("unrelated tables retained"); }
}

fn main() {
    independent();
    for root in args()[1..] {
        check_client(root, "Metadata/Items/Gems/SkillGemUncut1", 1, 0, 0);
        check_client(root, "Metadata/Items/Gems/SkillGemIceNova", 151, 0, 1);
        check_client(root, "Metadata/Items/Gems/SkillGemSkeletalFrostMage", 235, 1, 4);
        check_client(root, "Metadata/Items/Gem/SupportGemAbidingHex", 11, 0, 0);
        check_client(root, "Metadata/Items/Gem/SkillGemHydra", 14, 0, 2);
    }
}
