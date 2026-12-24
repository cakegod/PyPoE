namespace maintainer;
import game from "../game";
import dictionary;
import std;
const world_tables = ["WorldAreas", "Acts", "QuestFlags", "MonsterVarieties", "MonsterTypes", "MonsterCategories", "MonsterPacks", "MonsterPackEntries", "MapPins", "EndgameMaps", "Ascendancy", "Characters", "Tags", "Mods"];
const world_kinds = ["Area", "Act", "QuestFlag", "Monster", "MonsterType", "MonsterCategory", "MonsterPack", "MonsterPackEntry", "MapPin", "EndgameMap", "Ascendancy", "Character", "Tag", "Modifier"];
const world_area = 0; const world_act = 1; const world_quest = 2; const world_monster = 3; const world_type = 4; const world_category = 5;
const world_pack = 6; const world_entry = 7; const world_pin = 8; const world_map = 9; const world_ascendancy = 10; const world_character = 11; const world_tag = 12; const world_mod = 13;
enum AreaReview { Eligible, Scene, Unreleased, MissingIdentity, DuplicateIdentity, InvisibleName, NeverSet, UnknownFlag }
struct WorldActMatch { row: i32, count: i32 }
fn world_row(table: i64, row: i64) -> u8[>..] { return raw_lineage_row(world_kinds, table, row); }
fn world_visible(s: u8[:]) -> bool { return s.len > 0 && !starts_with(s, "[DNT") && !starts_with(s, "[UNUSED"); }
fn area_review(id: u8[:], name: u8[:], duplicates: i64, never: bool, unknown: bool) -> AreaReview {
    if contains(["NULL", "TN_WorldMap", "CharacterSelect", "G_login", "GallowsLoginFilming", "BlackTest", "Design", "Design_Lite", "Programming", "Programming_Lite", "CurrentTown", "G1_WorldMap", "G2_WorldMap", "G3_WorldMap", "G4_WorldMap", "G5_WorldMap", "G6_WorldMap"], id) { return AreaReview.Scene; }
    if contains(["G1_10", "G2_3s", "G2_8a", "G2_11", "G3_15", "G4_6", "G4_9_", "G4_12", "G4_14"], id) { return AreaReview.Unreleased; }
    if id.len == 0 || name.len == 0 { return AreaReview.MissingIdentity; }
    if duplicates != 1 { return AreaReview.DuplicateIdentity; }
    if !world_visible(name) { return AreaReview.InvisibleName; }
    if never { return AreaReview.NeverSet; } if unknown { return AreaReview.UnknownFlag; } return AreaReview.Eligible;
}
fn area_review_name(s: AreaReview) -> const u8[:] { return match s {
    Eligible => "eligible_known_exporter_checks", Scene => "excluded_internal_scene", Unreleased => "excluded_unverified_area", MissingIdentity => "held_missing_identity",
    DuplicateIdentity => "held_duplicate_identity", InvisibleName => "held_invisible_name", NeverSet => "excluded_never_set_flag", UnknownFlag => "held_unknown_required_flag",
}; }
fn world_policy(ts: game::Table[:], out: u8[>..]&) -> bool {
    var area_names = str(""); var area_ids: const u8[:][>..] = []; var counts = dictionary<const u8[:], i64> {};
    let areas = ts[world_area]; let flags = areas.column("RequiredFlags"); let name_col = areas.column("Name"); let act = areas.column("Act"); let id_col = areas.column("Id");
    for row in areas.count { let value, state = world_text(areas, row, id_col); if state == WorldTextState.Invalid { return false; }
        let at = area_names.len; area_names.append(value); area_ids.push(area_names[at..]); let n: i64& = counts.get_or_insert(area_ids[row], 0); n++; }
    var never_set = dictionary<i64, bool> {}; var missing_flags = dictionary<i64, bool> {};
    let quests = ts[world_quest]; let quest_id = quests.column("Id");
    for row in quests.count { let value, state = world_text(quests, row, quest_id); if state == WorldTextState.Invalid { return false; } if value == "NEVER_SET" { never_set.insert(row, true); } else if value.len == 0 { missing_flags.insert(row, true); } }
    var acts = dictionary<i64, WorldActMatch> {}; let a = ts[world_act]; let num = a.column("ActNumber");
    for row in a.count { let xs = a.cells(row, num); let value = xs.integer(0); if !xs.missing(0) && value > 0 { let hit: WorldActMatch& = acts.get_or_insert(value, WorldActMatch { row as i32, 0 }); hit.count++; } }
    var statuses: AreaReview[>..] = [];
    for row in areas.count {
        let refs, ok = areas.list(row, flags); if !ok { return false; } var never = false; var unknown = false;
        for i in refs.count { let v = refs.integer(i); if refs.missing(i) || v < 0 || v >= quests.count || missing_flags.contains(v) { unknown = true; } else if never_set.contains(v) { never = true; } }
        let name, state = world_text(areas, row, name_col); if state == WorldTextState.Invalid { return false; }
        let id = area_ids[row]; let count = counts.get(id); if !count { return false; }
        let status = area_review(id, name, count, never, unknown); statuses.push(status);
        let entity = world_row(world_area, row);
        if !raw_lineage_emit(out, world_area, str(row, "/Id,Name,RequiredFlags"), entity, "area exporter review", str("=", area_review_name(status)), "not a live availability claim", "derived_export_review") { return false; }
        let xs = areas.cells(row, act); let n = xs.integer(0);
        if !xs.missing(0) && n > 0 { let hit = acts.get(n); if hit && hit.count == 1 {
            if !raw_lineage_emit(out, world_area, str(row, "/Act"), entity, "act number candidate", world_row(world_act, hit.row), "unique matching positive ActNumber; not a DAT reference", "derived") { return false; }
        } else if !raw_lineage_emit(out, world_area, str(row, "/Act"), entity, "act number candidate", str("=", n), "no unique positive ActNumber match", "unresolved") { return false; } }
    }
    let conn = areas.column("Connections");
    for row in areas.count {
        if statuses[row] != AreaReview.Eligible { continue; } let refs, ok = areas.list(row, conn); if !ok { return false; }
        var seen = dictionary<i64, bool> {};
        for i in refs.count { let v = refs.integer(i); if !refs.missing(i) && v >= 0 && v < areas.count && statuses[v] == AreaReview.Eligible && seen.insert(v, true) {
            if !raw_lineage_emit(out, world_area, str(row, "/Connections/", i), world_row(world_area, row), "exporter connection candidate", world_row(world_area, v), "connection_ids; directional, filtered and deduplicated; no route guarantee", "derived_export_review") { return false; }
        } }
    }
    let ascend = ts[world_ascendancy]; let ac = ascend.column("Id"); let nc = ascend.column("Name"); let dc = ascend.column("Disabled");
    for row in ascend.count {
        let id, is = world_text(ascend, row, ac); let name, ns = world_text(ascend, row, nc); if is == WorldTextState.Invalid || ns == WorldTextState.Invalid { return false; }
        let cell = ascend.cells(row, dc); let d = cell.integer(0);
        let status = if d != 0 { "excluded_disabled" } else if id.len == 0 { "held_missing_id" } else if !world_visible(name) { "held_missing_or_hidden_name" } else { "named_enabled_flavour_unchecked" };
        if !raw_lineage_emit(out, world_ascendancy, str(row, "/Disabled,Id,Name"), world_row(world_ascendancy, row), "ascendancy exporter review", str("=", status), "not availability or complete exporter eligibility", "derived_export_review") { return false; }
    }
    return true;
}
fn with_world_lineage<F>(c: WorldLineageCapture, inputs: PassiveTopologyInput[:]) -> bool {
    let refs = [
        WorldReference { world_area, "Connections", world_area, "ref|list|ref|generic" }, WorldReference { world_area, "ParentTown", world_area, "ref|generic" },
        WorldReference { world_area, "RequiredFlags", world_quest, "ref|list|ref|out" }, WorldReference { world_area, "FlagOnEntered", world_quest, "ref|list|ref|out" },
        WorldReference { world_area, "Bosses_MonsterVarietiesKeys", world_monster, "ref|list|ref|out" }, WorldReference { world_area, "Monsters_MonsterVarietiesKeys", world_monster, "ref|list|ref|out" },
        WorldReference { world_area, "AreaMods", world_mod, "ref|list|ref|out" }, WorldReference { world_area, "Tags", world_tag, "ref|list|ref|out" },
        WorldReference { world_act, "WorldAreaMap", world_area, "ref|out" }, WorldReference { world_act, "WorldAreaTown", world_area, "ref|out" },
        WorldReference { world_act, "QuestFlags1", world_quest, "ref|list|ref|out" }, WorldReference { world_act, "QuestFlags2", world_quest, "ref|list|ref|out" },
        WorldReference { world_monster, "MonsterType", world_type, "ref|out" }, WorldReference { world_monster, "MonsterCategory", world_category, "ref|out" }, WorldReference { world_monster, "Questflag", world_quest, "ref|out" }, WorldReference { world_category, "Tag", world_tag, "ref|out" },
        WorldReference { world_pack, "WorldAreas", world_area, "ref|list|ref|out" }, WorldReference { world_pack, "WorldAreas2", world_tag, "ref|list|ref|out" }, WorldReference { world_pack, "BossMonsters", world_monster, "ref|list|ref|out" }, WorldReference { world_pack, "AdditionalMonsters", world_monster, "ref|list|ref|out" },
        WorldReference { world_entry, "MonsterPacksKey", world_pack, "ref|out" }, WorldReference { world_entry, "MonsterVarietiesKey", world_monster, "ref|out" },
        WorldReference { world_pin, "WorldArea", world_area, "ref|out" }, WorldReference { world_pin, "WorldAreasKeys", world_area, "ref|list|ref|out" }, WorldReference { world_pin, "ParentMapPin", world_pin, "ref|generic" }, WorldReference { world_map, "WorldArea", world_area, "ref|out" }, WorldReference { world_map, "MonsterPacks", world_pack, "ref|list|ref|out" },
        WorldReference { world_ascendancy, "Character", world_character, "ref|out" }, WorldReference { world_ascendancy, "BaseAscendancy", world_ascendancy, "ref|generic" }];
    let fields = [
        WorldField { world_area, "Act", "int" }, WorldField { world_area, "AreaLevel", "int" }, WorldField { world_area, "MaxLevel", "int" },
        WorldField { world_area, "IsTown", "bool" }, WorldField { world_area, "IsHideout", "bool" }, WorldField { world_area, "HasWaypoint", "bool" }, WorldField { world_area, "IsMapArea", "bool" }, WorldField { world_area, "IsUniqueMapArea", "bool" },
        WorldField { world_act, "ActNumber", "int" }, WorldField { world_act, "IsEndGame", "bool" }, WorldField { world_entry, "Weight", "int" }, WorldField { world_pack, "MinLevel", "int" }, WorldField { world_pack, "MaxLevel", "int" }, WorldField { world_pack, "BossMonsterSpawnChance", "int" }, WorldField { world_pack, "BossCount", "int" },
        WorldField { world_monster, "BossHealthBar", "bool" }, WorldField { world_type, "IsSummoned", "bool" }, WorldField { world_pin, "Act", "int" }, WorldField { world_ascendancy, "ClassNo", "int" }, WorldField { world_ascendancy, "Disabled", "bool" },
        WorldField { world_area, "Name", "ref|string" }, WorldField { world_monster, "Name", "ref|string" }, WorldField { world_category, "Name", "ref|string" }, WorldField { world_ascendancy, "Name", "ref|string" }, WorldField { world_character, "Name", "ref|string" },
        WorldField { world_act, "UI_Title", "ref|string" }, WorldField { world_pin, "FlavourText", "ref|string" }, WorldField { world_map, "FlavourText", "ref|string" }];
    let ids = [world_area, world_act, world_quest, world_monster, world_type, world_pack, world_entry, world_pin, world_ascendancy, world_character, world_tag, world_mod];
    let pairs: RawLineagePair[>..] = [];
    return with_raw_lineage(c, inputs, RawLineageSpec { names: world_tables, kinds: world_kinds, references: refs, fields: fields, identities: ids, pairs: pairs, sparse_from: world_tag, .. }) { sources, rows, tables =>
        if !world_policy(tables, rows) { false } else { F(sources, rows[..]); true }
    };
}
