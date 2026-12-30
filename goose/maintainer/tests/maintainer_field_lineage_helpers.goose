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

const lineage_build = "1.0.0.5.3";
const lineage_id = "Metadata/Items/Weapons/TestBow";
fn lineage_raw(columns: game::Column[:]) -> u8[>..] {
    let last = columns[columns.len - 1]; var raw = str(""); binary::write_u32le(raw, 1); raw.resize(4 + last.offset + last.size, 0); raw.append("\xbb\xbb\xbb\xbb\xbb\xbb\xbb\xbb"); return raw;
}
fn lineage_put(raw: u8[>..]&, cols: game::Column[:], name: u8[:], n: i64) {
    for c in cols { if c.name == name { for i in min(c.size, 8) { raw[4 + c.offset + i] = (n >> (i * 8) & 255) as u8; } return; } } abort(name);
}

fn lineage_text(raw: u8[>..]&, cols: game::Column[:], name: u8[:], value: u8[:]) {
    let last = cols[cols.len - 1]; let off = raw.len - (4 + last.offset + last.size); lineage_put(raw, cols, name, off);
    for ch in value { raw.push(ch); raw.push(0); } raw.append([0; 4]);
}
fn lineage_gem_table(name: u8[:], support: bool = false) -> u8[>..] {
    let cols = game::schema(2, lineage_build, name); var raw = lineage_raw(cols);
    if name == "BaseItemTypes" { lineage_text(raw, cols, "Id", "Metadata/Items/Gems/TestSkill"); lineage_text(raw, cols, "Name", "Test Skill"); lineage_put(raw, cols, "ItemClass", 0); }
    else if name == "ItemClasses" { lineage_text(raw, cols, "Id", "Active Skill Gem"); }
    else if name == "SkillGems" {
        lineage_put(raw, cols, "BaseItemType", 0); lineage_put(raw, cols, "CraftingLevel", 3); lineage_put(raw, cols, "GemEffects", 1);
        for c in cols { if c.name == "GemEffects" { raw[4 + c.offset + 8] = 8; } }
        raw.append([0; 16]);
    } else if name == "GemEffects" { lineage_text(raw, cols, "Id", "TestVariant"); lineage_text(raw, cols, "Name", "Test Skill"); lineage_put(raw, cols, "GrantedEffect", 0); }
    else if name == "GrantedEffects" { lineage_text(raw, cols, "Id", "TestPlayer"); lineage_put(raw, cols, "CastTime", 1250); lineage_put(raw, cols, "IsSupport", if support { 1 } else { 0 }); }
    return raw;
}
