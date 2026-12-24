import game from "../game";
import dictionary;
import std;

fn off_atlas(id: u8[:]) -> bool {
    let prefix = "Metadata/Items/Maps/MapWorlds";
    if !starts_with(id, prefix) { return false; }
    for key in split("Chimera Hydra Minotaur Phoenix VaalTemple HarbingerLow HarbingerMid HarbingerHigh HarbingerUber Trialmaster Sanctuary Citadel Fortress Abomination Ziggurat CourtyardOfWasting ChambersOfImpurity TheatreOfLies SynthesisedWorld", ' ') { if key == id[prefix.len..] { return true; } }
    return false;
}
fn map_column(id: u8[:]) -> u8[>..] {
    let aliases = ["Scourge", "Kalandra", "Ancestor", "Secrets", "Mirage", "Abyssal"];
    for key, i in ["Hellscape", "Lake", "Ancestral", "Mercenaries", "Faridun", "Deepwater"] { if id == key { return str(aliases[i], "Tier"); } }
    return str(id, "Tier");
}
fn index_map_tiers(tiers: game::Table&, index: dictionary<i64, i64>&) {
    let key = tiers.column("MapsKey");
    for i in tiers.count {
        let cells = tiers.cells(i, key);
        index.insert(if cells.missing(0) { -1 } else { cells.integer(0) }, i);
    }
}

fn map_series_tier(tiers: game::Table&, index: dictionary<i64, i64>&, map_row: i64, selected: game::Column, item_id: u8[:]) -> i64 {
    let row = index.get(map_row);
    guard row else { return 0; }
    fn value(col: game::Column) -> i64 {
        let cells = tiers.cells(row, col);
        return if cells.missing(0) { -1 } else { cells.integer(0) };
    }
    let tier = value(selected);
    if tier != 0 || !off_atlas(item_id) { return tier; }
    var last = 0;
    for col in tiers.columns {
        if col.offset >= selected.offset { break; }
        if ends_with(col.name, "Tier") {
            let previous = value(col);
            if previous > 0 { last = previous; }
        }
    }
    return last;
}
