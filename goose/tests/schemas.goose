import game from "../game";
import std;

fn main() {
    // Measured from the client separators, independent of the schema generator.
    for name, i in ["AtlasThreadTiers", "AtlasThreadTypes", "CustomAddModCurrency", "EndgamePlayerHideoutRewards", "HideoutDoodads", "MapDevices"] {
        let columns = game::schema(1, "", name);
        let last = columns[columns.len - 1];
        if last.offset + last.size != [93, 152, 108, 56, 157, 126][i] { abort(name); }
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
