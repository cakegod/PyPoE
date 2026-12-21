import game from "../game";
import std;
import binary;

fn main() {
    // The pinned PoE 1 reference rejects mismatched 3.30.0.9.2 layouts. Never ignore a row tail.
    for name, i in ["AtlasThreadTiers", "AtlasThreadTypes", "CustomAddModCurrency", "EndgamePlayerHideoutRewards", "HideoutDoodads", "MapDevices"] {
        let columns = game::schema(1, "", name);
        let last = columns[columns.len - 1];
        let width = [93, 152, 108, 56, 157, 126][i];
        var sample: u8[>..] = [];
        binary::write_u32le(sample, 1);
        sample.resize(4 + width, 0);
        sample.resize(12 + width, 0xbb);
        if last.offset + last.size != width && game::open_dat(sample, columns, 8).width != 0 { abort(name); }
    }
    for patch, i in ["1.0.0.1", "1.0.0.2.6", "1.0.0.2.8"] {
        for name, j in ["BaseItemTypes", "Characters", "CharacterMeleeSkills", "EndgameMapContentVisualIdentity", "VeiledModArt", "QuestRewards", "PassiveSkillQuestStaticRewards"] {
            let columns = game::schema(2, patch, name);
            let last = columns[columns.len - 1];
            let widths = [365, 672, 48, 43, 104, 208, 73];
            if last.offset + last.size != widths[j] + (if i > 0 && j >= 5 { 16 } else { 0 }) { abort(name); }
            if name == "Characters" && (columns[50].name != "DeadRinger" || columns[51].name != "Reflection") { abort("character column order"); }
        }
    }
    if game::schema(2, "0.5.5.10", "VeiledModArt").len > 0 { abort("unexpected legacy table"); }
}
