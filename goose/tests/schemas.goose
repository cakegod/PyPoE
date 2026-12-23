import json;
import storage from "../storage";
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

fn header_for(patch: u8[:], name: u8[:]) -> u8[>..] {
    for spec in game::catalog(2, patch) {
        if spec.name == name { return storage::headers(spec.header); }
    }
    return str("");
}

fn check_keys<T>(t: T&, patch: u8[:], name: u8[:], keys: const u8[:][:], target: u8[:]) {
    let raw = header_for(patch, name);
    let headers = split(raw, 0);
    t.truth(headers.len >= 3);
    var nodes: json::Node[>..] = [];
    var decoded: u8[>..] = [];
    let root, err = json::parse(headers[2], nodes, decoded);
    t.is_some(root, err);
    for key in keys {
        let field = json::member(root, key);
        if target.len == 0 { t.is_none(field, key); continue; }
        let value, ok = json::as_string(json::member(field, "key"));
        t.truth(ok, key);
        t.equal(value, target, key);
    }
}

fn test_map_pins(t: Test&) {
    for patch, i in ["1.0.0.4.3", "1.0.0.5.2"] {
        let cols = game::schema(2, patch, "MapPins");
        let last = cols[cols.len - 1];
        t.equal(last.offset + last.size, [226, 258][i]);
        check_keys(t, patch, "MapPins.dat", ["RequiredPassiveSkills", "ExcludedPassiveSkills"], if i == 0 { "" } else { "PassiveSkills.dat" });
    }
}

fn test_visual_identity_tail(t: Test&) {
    let cols = game::schema(2, "1.0.0.2.8", "ItemVisualIdentity");
    t.equal(cols[cols.len - 7].name, "Key0");
    for i in 6 {
        let c = cols[cols.len - 6 + i];
        t.equal(c.name, str("Unknown", 29 + i));
        t.equal(c.encoding, "ref|string");
    }
}

fn field_value(table: game::Table&, name: u8[:]) -> i64 {
    let cells = table.cells(0, table.column(name));
    return cells.integer(0);
}

fn test_affinity_slots(t: Test&) {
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
        t.named(patch) {
            check_keys(t, patch, "Affinities.dat", keys, "Stats.dat");
            let cols = game::schema(2, patch, "Affinities");
            let table = game::open_dat(raw, cols, 8);
            t.equal(table.width, width);
            t.equal(field_value(table, "Unknown0"), -23);
            let id, ok = table.text(0, table.column("Id"));
            t.truth(ok);
            t.equal(id, "Hello world");
            for key, i in keys {
                t.equal(field_value(table, key), 4294967297 + i);
                t.equal(field_value(table, str("Unknown", i + 1)), -1 - i);
            }
        };
    }
}
