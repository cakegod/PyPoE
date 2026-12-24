import dictionary;
import json;
import storage from "../storage";
import game from "../game";
import std;
import binary;
import testing from "../../tools/vendor/goose-test/testing";

fn test_poe1_schema_widths(t: Test&) {
    // Observed strides in 3.30.0.9.2. Require the exact width, not just rejection on mismatch.
    for name, i in ["AtlasThreadTiers", "AtlasThreadTypes", "CustomAddModCurrency", "EndgamePlayerHideoutRewards", "HideoutDoodads", "MapDevices"] {
        let columns = game::schema(1, "", name);
        let last = columns[columns.len - 1];
        let width = [93, 152, 108, 56, 157, 126][i];
        var sample: u8[>..] = [];
        binary::write_u32le(sample, 1);
        sample.resize(4 + width, 0);
        sample.resize(12 + width, 0xbb);
        t.context("schema", name) {
            t.equal(last.offset + last.size, width);
            t.equal(game::open_dat(sample, columns, 8).width, width);
        };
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

fn header_for(patch: u8[:], name: u8[:], game_id: i64 = 2) -> u8[>..] {
    for spec in game::catalog(game_id, patch) {
        if spec.name == name { return storage::headers(spec.header); }
    }
    return str("");
}

fn check_keys<T>(t: T&, patch: u8[:], name: u8[:], keys: const u8[:][:], target: u8[:], game_id: i64 = 2) {
    let raw = header_for(patch, name, game_id);
    let headers = split(raw, 0);
    t.truth(headers.len >= 3);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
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

fn test_reviewed_targets(t: Test&) {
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

fn test_crafting_list_boundary(t: Test&) {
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
        t.truth(valid && ok);
        t.equal(values.integer(0), 1);
        t.equal(categories.integer(0), 6);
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

fn metadata_string(node: json::Node&, key: u8[:]) -> const u8[:] {
    let value, ok = json::as_string(json::member(node, key));
    return value;
}

fn integer_key(kind: game::Kind) -> bool {
    return kind == game::Kind.Signed || kind == game::Kind.Unsigned || kind == game::Kind.Ref;
}

// Compare the ordered export metadata to the native reader, resolving named
// keys against the selected game's catalogue rather than the latest patch.
fn bundled_table<T>(t: T&, spec: game::TableSpec, game_id: i64, layouts: dictionary<const u8[:], const u8[:]>&) {
    let word = if game_id == 1 { 4 } else { 8 };
    let columns = game::layout(spec.description, word);
    t.truth(columns.len > 0);
    let raw = storage::headers(spec.header);
    let headers = split(raw, 0);
    var nodes:   json::Node[>..] = [];
    var decoded: u8[>..]         = [];
    let physical, error = json::parse(headers[0], nodes, decoded);
    guard physical else { t.fail(error); return; }
    var i = 0;
    json::each(physical) { field =>
        let col = columns[i]; i++;
        t.equal(metadata_string(field, "name"), col.name);
        t.equal(metadata_string(field, "type"), col.encoding);
        let key = metadata_string(field, "key");
        let id = metadata_string(field, "key_id");
        let offset, ok = json::as_i64(json::member(field, "key_offset"));
        t.truth(ok && (offset == 0 || (key.len > 0 && id.len == 0)));
        let enumeration = metadata_string(field, "enum");
        if enumeration.len > 0 {
            t.truth(integer_key(col.kind));
            t.truth(find(embed_file("../data/enums.tsv"), str(game_id, "\t", enumeration, "\t")) >= 0, enumeration);
        }
        if key.len == 0 { t.equal(id.len, 0); }
        else {
            t.equal(enumeration, "");
            let target = layouts.get(key);
            t.is_some(target, key);
            if id.len == 0 { t.truth(integer_key(col.kind), col.name); }
            else if target {
                let other = game::layout(target, word);
                t.truth(any(other) { it.name == id && !it.many && ((integer_key(col.kind) && integer_key(it.kind)) || (col.kind == game::Kind.Text && it.kind == game::Kind.Text)) }, id);
            }
        }
    };
    t.equal(i, columns.len);
    let last = columns[i - 1];
    var row: u8[>..] = [];
    binary::write_u32le(row, 1);
    row.resize(4 + last.offset + last.size, 0);
    row.push_n(0xbb, 8);
    t.equal(game::open_dat(row, columns, word).count, 1);
    if headers[1] == "[]" { return; }
    let virtuals, err = json::parse(headers[3], nodes, decoded);
    guard virtuals else { t.fail(err); return; }
    json::each(virtuals) { field =>
        let label = metadata_string(field, "name");
        t.is_false(any(columns) { it.name == label }, label);
        let inputs = json::member(field, "fields");
        let zip, valid = json::as_bool(json::member(field, "zip"));
        let alias, known = json::as_bool(json::member(field, "alias"));
        t.truth(valid && known && !(alias && zip));
        var count = 0;
        if inputs {
            json::each(inputs) { input =>
                let name, text = json::as_string(input);
                t.truth(text);
                let group = json::member(virtuals, name);
                if group {
                    t.is_false(name == label, name);
                    if zip {
                        let nested, present = json::as_bool(json::member(group, "zip"));
                        t.truth(present && !nested, name);
                    }
                }
                else { t.truth(any(columns) { it.name == name && (!zip || it.many) }, name); }
                count++;
            };
        }
        t.truth(count > 0 && (!alias || count == 1), label);
    };
}

fn bundled_catalog<T>(t: T&, game_id: i64, patch: u8[:], count: i64) {
    let tables = game::catalog(game_id, patch);
    let reload = game::catalog(game_id, patch);
    t.equal(tables.len, count);
    t.equal(reload.len, count);
    let digest = game::layout_digest_for(game_id, patch);
    t.equal(digest.len, 64);
    let expected = if game_id == 1 { "6bb76ede5bf3daaa7bbc2fd5080ef13b7b3dff63cf751e2d395e04645c6b0a24" }
        else { "41cc6aad8fc0020738b59536bd63fe282c2cc9180570aafa98f7d2d02c53a66e" };
    t.equal(digest, expected);
    var layouts = dictionary<const u8[:], const u8[:]> {};
    for spec in tables { t.truth(layouts.insert(spec.name, spec.description), spec.name); }
    for spec, i in tables {
        t.named(spec.name) {
            t.equal(reload[i].name, spec.name);
            t.equal(reload[i].header, spec.header);
            t.equal(reload[i].description, spec.description);
            bundled_table(t, spec, game_id, layouts);
        };
    }
}

fn test_poe1_bundled_references(t: Test&) { bundled_catalog(t, 1, "", 999); }
fn test_poe2_bundled_references(t: Test&) { bundled_catalog(t, 2, embed_file("../data/default-build"), 1398); }

fn test_payload_list_stride(t: Test&) {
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
            t.truth(valid);
            t.equal(values.size, 16);
            t.equal(values.integer(1), 11);
        }
    }
}

fn test_patch_101_layouts(t: Test&) {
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

fn test_duplicant_signed_list(t: Test&) {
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
        t.truth(valid);
        t.equal(values.integer(0), -50);
        t.equal(values.integer(1), 1);
    }
}
