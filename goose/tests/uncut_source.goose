import std;
import os;
import binary;
import game from "../game";
import storage from "../storage";
import gems from "../gems";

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
    let ref = "{\"Id\":\"Metadata/Gem\",\"row\":0,\"table\":\"BaseItemTypes.dat64\"}";
    let expected = str("{\"commands\":[],\"diagnostics\":[],\"item\":", ref, ",\"tables\":{\"BaseItemTypes.dat64\":[{\"fields\":{\"Id\":\"Metadata/Gem\",\"ItemClass\":0,\"Name\":\"Gém\",\"DropLevel\":null,\"Flag\":true,\"HASH32\":4294967294,\"Tags\":[9,null]},\"ref\":", ref, ",\"resolved\":{\"ItemClass\":{\"Id\":\"UncutSkillGemStackable\",\"row\":0,\"table\":\"ItemClasses.dat64\"}}}]},\"variants\":[]}");
    let archive = uncut_source(gem, 0, err);
    if archive != expected || err.len != 0 { print(archive); abort(err); }
    gem.tables.insert("SkillGems", game::open_dat(related, scols, 8));
    if uncut_source(gem, 0, err).len != 0 || err != "An uncut gem with SkillGems rows needs the full source walker." { abort("accepted a partial archive"); }
}

fn main() {
    independent();
    if args().len == 1 { return; }
    var index = storage::Index {};
    var plan = GemTablePlan { index };
    var gem = GemData { args()[1], "1.0.0.5.3", "English" };
    var err: u8[>..] = [];
    if !plan.gem_catalogue(gem, err) { abort(err); }
    let archive = uncut_source(gem, 3, err);
    if err.len != 0 { abort(err); }
    print(archive);
}
