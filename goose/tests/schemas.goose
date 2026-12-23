import game from "../game";
import std;
import binary;
import testing from "../../tools/vendor/goose-test/testing";

fn test_poe1_schema_widths(t: Test&) {
    // The pinned PoE 1 reference rejects mismatched 3.30.0.9.2 layouts. Never ignore a row tail.
    for name, i in ["AtlasThreadTiers", "AtlasThreadTypes", "CustomAddModCurrency", "EndgamePlayerHideoutRewards", "HideoutDoodads", "MapDevices"] {
        let columns = game::schema(1, "", name);
        let last = columns[columns.len - 1];
        let width = [93, 152, 108, 56, 157, 126][i];
        var sample: u8[>..] = [];
        binary::write_u32le(sample, 1);
        sample.resize(4 + width, 0);
        sample.resize(12 + width, 0xbb);
        let rejected = last.offset + last.size != width && game::open_dat(sample, columns, 8).width != 0;
        t.context("schema", name) { t.equal(rejected, false); };
    }
}

fn test_poe2_schema_widths(t: Test&) {
    let widths = [365, 672, 48, 43, 104, 208, 73];
    let names = ["BaseItemTypes", "Characters", "CharacterMeleeSkills", "EndgameMapContentVisualIdentity", "VeiledModArt", "QuestRewards", "PassiveSkillQuestStaticRewards"];
    for patch, i in ["1.0.0.1", "1.0.0.2.6", "1.0.0.2.8"] {
        for name, j in names {
            let columns = game::schema(2, patch, name);
            let last = columns[columns.len - 1];
            let expected = widths[j] + (if i > 0 && j >= 5 { 16 } else { 0 });
            t.context("schema", str(patch, "/", name)) {
                t.equal(last.offset + last.size, expected);
                if name == "Characters" {
                    t.equal(columns[50].name, "DeadRinger");
                    t.equal(columns[51].name, "Reflection");
                }
            };
        }
    }
}

fn test_legacy_schema_absent(t: Test&) {
    let legacy = game::schema(2, "0.5.5.10", "VeiledModArt");
    t.equal(legacy.len, 0);
}
