import dictionary;
import json;
import storage from "../storage";
import game from "../game";
import std;
import binary;
import testing;
import .schemas_helpers;

fn poe1_schema_widths(t: Test&) {
    // Observed strides in 3.30.0.9.2. Require the exact width, not just rejection on mismatch.
    for name, i in ["AtlasThreadTiers", "AtlasThreadTypes", "CustomAddModCurrency", "EndgamePlayerHideoutRewards", "HideoutDoodads", "MapDevices"] {
        let columns = game::schema(1, "", name);
        let last = columns[columns.len - 1];
        let width = [93, 152, 108, 56, 157, 126][i];
        var sample: u8[>..] = [];
        binary::write_u32le(sample, 1);
        sample.resize(4 + width, 0);
        sample.resize(12 + width, 0xbb);
        {
            t.equal(last.offset + last.size, width);
            t.equal(game::open_dat(sample, columns, 8).width, width);
        }
    }
}

fn poe2_schema_widths(t: Test&) {
    let widths = [365, 672, 48, 43, 104, 208, 73];
    let names = ["BaseItemTypes", "Characters", "CharacterMeleeSkills", "EndgameMapContentVisualIdentity", "VeiledModArt", "QuestRewards", "PassiveSkillQuestStaticRewards"];
    for patch, i in ["1.0.0.1", "1.0.0.2.6", "1.0.0.2.8"] {
        for name, j in names {
            let columns = game::schema(2, patch, name);
            let last = columns[columns.len - 1];
            let expected = widths[j] + (if i > 0 && j >= 5 { 16 } else { 0 });
            {
                t.equal(last.offset + last.size, expected);
                if name == "Characters" {
                    t.equal(columns[50].name, "DeadRinger");
                    t.equal(columns[51].name, "Reflection");
                }
            }
        }
    }
}

fn legacy_schema_absent(t: Test&) {
    let legacy = game::schema(2, "0.5.5.10", "VeiledModArt");
    t.equal(legacy.len, 0);
}

fn reviewed_targets(t: Test&) {
    check_keys(t, "", "EnvironmentTransitions.dat", ["Environment"], "MiscObjects.dat", 1);
    for patch in ["0.5.5.10", "1.0.0.4.3", "1.0.0.5.3", "1.0.1.1"] {
        check_keys(t, patch, "EnvironmentTransitions.dat", ["Environment"], "MiscObjects.dat");
        if patch == "0.5.5.10" { continue; }
        check_keys(t, patch, "Expedition2Runes.dat", ["Key1"], "Mods.dat");
        check_keys(t, patch, "MonsterVarieties.dat", ["Keys3"], "Mods.dat");
        check_keys(t, patch, "UniqueSoulEntrapment.dat", ["Keys1"], "Mods.dat");
        check_keys(t, patch, "ConquerorsRangedEffects.dat", ["Key0"], "MiscObjects.dat");
        check_keys(t, patch, "GrantedEffectStatSetsBooleanTemplates.dat", ["Keys0"], "Stats.dat");
    }
}

fn crafting_list_boundary(t: Test&) {
    // One four-byte value immediately followed by a foreign row, not a single 64-bit key.
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 1);
    raw.resize(4 + 76, 0);
    for value in [1, 8, 1, 12] { binary::write_i64le(raw, value); }
    raw.resize(4 + 206, 0);
    raw.push_n(0xbb, 8);
    binary::write_i32le(raw, 1);
    binary::write_i64le(raw, 6);
    raw.push_n(0, 8);
    for patch in ["0.5.5.10", "1.0.0.5.3"] {
        let cols = game::schema(2, patch, "CraftingBenchOptions");
        let table = game::open_dat(raw, cols, 8);
        let values, valid = table.list(0, table.column("Keys1"));
        let categories, ok = table.list(0, table.column("CraftingCategory"));
        t.check(valid && ok);
        t.equal(values.integer(0), 1);
        t.equal(categories.integer(0), 6);
    }
}

fn map_pins(t: Test&) {
    for patch, i in ["1.0.0.4.3", "1.0.0.5.2"] {
        let cols = game::schema(2, patch, "MapPins");
        let last = cols[cols.len - 1];
        t.equal(last.offset + last.size, [226, 258][i]);
        check_keys(t, patch, "MapPins.dat", ["RequiredPassiveSkills", "ExcludedPassiveSkills"], if i == 0 { "" } else { "PassiveSkills.dat" });
    }
}

fn visual_identity_tail(t: Test&) {
    let cols = game::schema(2, "1.0.0.2.8", "ItemVisualIdentity");
    t.equal(cols[cols.len - 7].name, "Key0");
    for i in 6 {
        let c = cols[cols.len - 6 + i];
        t.equal(c.name, str("Unknown", 29 + i));
        t.equal(c.encoding, "ref|string");
    }
}

fn affinity_slots(t: Test&) {
    var raw: u8[>..] = [];
    binary::write_u32le(raw, 1);
    binary::write_i64le(raw, 4);
    raw.push_n(0, 8);
    binary::write_i32le(raw, -23);
    binary::write_i64le(raw, 8);
    binary::write_i64le(raw, 41);
    raw.push_n(0, 8);
    for i in 7 {
        binary::write_i64le(raw, 4294967297 + i);
        raw.push_n(0, 8);
    }
    for i in 7 { binary::write_i32le(raw, (-1 - i) as i32); }
    let width = raw.len - 4;
    raw.push_n(0xbb, 8);
    for c in "Hello world" { binary::write_u16le(raw, c); }
    raw.push_n(0, 4);
    let keys = ["Stat1", "Stat2", "Stat3", "Stat4", "Stat5", "Stat6", "Stat7"];
    for patch in ["1.0.0.1", "1.0.0.2.8"] {
        t.it(patch) {
            check_keys(t, patch, "Affinities.dat", keys, "Stats.dat");
            let cols = game::schema(2, patch, "Affinities");
            let table = game::open_dat(raw, cols, 8);
            t.equal(table.width, width);
            t.equal(field_value(table, "Unknown0"), -23);
            let id, ok = table.text(0, table.column("Id"));
            t.check(ok);
            t.equal(id, "Hello world");
            for key, i in keys {
                t.equal(field_value(table, key), 4294967297 + i);
                t.equal(field_value(table, str("Unknown", i + 1)), -1 - i);
            }
        };
    }
}

fn poe1_bundled_references(t: Test&) { bundled_catalog(t, 1, "", 999); }
fn poe2_bundled_references(t: Test&) { bundled_catalog(t, 2, embed_file("../data/default-build"), 1398); }

fn payload_list_stride(t: Test&) {
    for patch in ["0.5.5.10", "1.0.1.1"] {
        for name, i in ["EndgameMapContentAddition", "MonsterVarieties"] {
            let fields = game::schema(2, patch, name);
            let last = fields[fields.len - 1];
            var raw: u8[>..] = [];
            binary::write_u32le(raw, 1);
            raw.resize(4 + [40, 835][i], 0);
            binary::write_i64le(raw, 2);
            binary::write_i64le(raw, 8);
            raw.resize(4 + last.offset + last.size, 0);
            raw.push_n(0xbb, 8);
            for n in [0, 0, 11, 0] { binary::write_i64le(raw, n); }
            let table = game::open_dat(raw, fields, 8);
            let values, valid = table.list(0, table.column(["Data0", "Data1"][i]));
            t.check(valid);
            t.equal(values.size, 16);
            t.equal(values.integer(1), 11);
        }
    }
}

fn patch_101_layouts(t: Test&) {
    let names = ["GraphicalItemExchange", "PassiveJewelArt", "RogueExiles", "ConquerorsTroopVeterancy", "DuplicantType", "EndgameQuickActionButtons", "AzmeriArtVariations", "RogueExileVisualArmourOverride"];
    for patch, i in ["1.0.0.5.3", "1.0.1.1"] {
        for name, j in names {
            let fields = game::schema(2, patch, name);
            let width = if fields.len == 0 { 0 } else { fields[fields.len - 1].offset + fields[fields.len - 1].size };
            let expected = if i == 0 { [76, 48, 256, 16, 111, 81, 0, 0][j] } else { [92, 56, 272, 24, 110, 90, 72, 36][j] };
            t.equal(width, expected, name);
        }
        check_keys(t, patch, "RogueExiles.dat", ["VampireName"], if i == 0 { "" } else { "Words.dat" });
    }
    let patch = "1.0.1.1";
    let types = game::schema(2, patch, "DuplicantType");
    t.equal(types[4].name, "Stat1");
    t.equal(types[4].offset, 11);
    check_keys(t, patch, "GraphicalItemExchange.dat", ["Confirmation"], "ClientStrings2.dat");
    check_keys(t, patch, "AzmeriArtVariations.dat", ["Portal", "FogBurningAura", "Fog", "FinalNova"], "MiscAnimated.dat");
    check_keys(t, patch, "RogueExileVisualArmourOverride.dat", ["RogueExile"], "RogueExiles.dat");
    check_keys(t, patch, "RogueExileVisualArmourOverride.dat", ["Visual"], "ItemVisualIdentity.dat");
}

fn duplicant_signed_list(t: Test&) {
    for patch, i in ["1.0.0.5.3", "1.0.1.1"] {
        let fields = game::schema(2, patch, "DuplicantType");
        var raw: u8[>..] = [];
        binary::write_u32le(raw, 1);
        raw.resize(4 + 79 - i, 0);
        binary::write_i64le(raw, 2);
        binary::write_i64le(raw, 8);
        raw.push_n(0, 16);
        raw.push_n(0xbb, 8);
        binary::write_i32le(raw, -50);
        binary::write_i32le(raw, 1);
        let table = game::open_dat(raw, fields, 8);
        let values, valid = table.list(0, table.column("Data0"));
        t.check(valid);
        t.equal(values.integer(0), -50);
        t.equal(values.integer(1), 1);
    }
}
