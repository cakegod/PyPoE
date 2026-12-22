import formats from "../formats";
import std;
import os;

fn main() {
    var raw: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/test.idl", raw) { abort("missing idl fixture"); }
    var file = formats::IdlFile {};
    if !formats::parse_idl(raw, file) { abort("parse idl"); }
    if file.records.len != 3 { abort("idl record count"); }
    let destinations = ["Art/2DArt/Test1", "Art/2DArt/Test2", "Art/2DArt/Test3"];
    let coords = [[0, 0, 1, 1], [1, 0, 2, 1], [0, 1, 2, 2]];
    for record, i in file.records {
        if record.destination != destinations[i] || record.source != "Art/Textures/Test.dds" { abort("idl text"); }
        for value, j in [record.x1, record.y1, record.x2, record.y2] {
            if value != coords[i][j] { abort("idl coordinate"); }
        }
        if formats::idl_width(record) != coords[i][2] - coords[i][0] || formats::idl_height(record) != coords[i][3] - coords[i][1] { abort("idl size"); }
    }
    if file.sources.len != 1 { abort("idl source interning"); }
    let extra = formats::IdlRecord { "Art/2DArt/Extra", "Art/Textures/Test.dds", 0, 2, 3, 3 };
    for i in 3 {
        let record = formats::IdlRecord { destinations[i], "Art/Textures/Test.dds", coords[i][0], coords[i][1], coords[i][2], coords[i][3] };
        if record.destination != destinations[i] || record.source != "Art/Textures/Test.dds" || record.x1 != coords[i][0] || record.y1 != coords[i][1] || record.x2 != coords[i][2] || record.y2 != coords[i][3] { abort("record fields"); }
        let same = record;
        let copy_record = formats::IdlRecord { destinations[i], "Art/Textures/Test.dds", coords[i][0], coords[i][1], coords[i][2], coords[i][3] };
        if record != same || record != copy_record || record == extra { abort("record equality"); }
    }
    if file.warnings.len != 7 { abort("idl warning count"); }
    if !starts_with(file.warnings[0], "Malformed IDL line 2: ") { abort("idl first warning"); }
    if file.warnings[6] != "Malformed IDL line 13: 'garbage data'" { abort("idl last warning"); }

    var write_file_data = formats::IdlFile {};
    write_file_data.records.push(formats::IdlRecord { "Art/2DArt/Test1", "Art/Textures/Test.dds", 0, 0, 1, 1 });
    write_file_data.records.push(formats::IdlRecord { "Art/2DArt/Test2", "Art/Textures/Test.dds", 1, 0, 2, 1 });
    write_file_data.records.push(formats::IdlRecord { "Art/2DArt/Test3", "Art/Textures/Test.dds", 0, 1, 2, 2 });
    var out: u8[>..] = [];
    formats::write_idl(write_file_data, out);
    var expected: u8[>..] = [];
    if !read_file("tests/unit/game/formats/fixtures/test_write.idl", expected) { abort("missing write fixture"); }
    if out != expected { abort("idl write bytes"); }

    let combined = formats::IdlFile {};
    if combined.records.len != 0 { abort("new IDL"); }
    combined.records.push(extra);
    combined.records.append(file.records);
    if combined.records.len != 4 || combined.records[0] != extra || combined.records[1..] != file.records { abort("extend order"); }
    let streamed = formats::IdlFile {};
    if !formats::parse_idl(out, streamed) || out != expected { abort("borrowed stream"); }
    if streamed.records.len != file.records.len { abort("record count"); }
    for r, i in streamed.records { if !formats::same_record(r, file.records[i]) { abort("record values"); } }
    for stop in [0, 1, 2] {
        let records = formats::IdlFile {};
        records.records.push(extra);
        let ok = formats::extend_idl(records, file.records) { record, i => i != stop };
        if ok || records.records.len != 1 || records.records[0] != extra { abort("partial IDL extension"); }
    }
    if !(formats::extend_idl(combined, file.records) { record, i => true }) || combined.records.len != 7 { abort("IDL commit"); }
    let source = "// comment\n\"Art/A\" \"Tex/B.dds\" 1 2 3 4\ngarbage\n";
    var encoded: u8[>..] = [];
    formats::encode_utf16le(source, encoded, true);
    var small = formats::IdlFile {};
    if !formats::parse_idl(encoded, small) { abort("parse small idl"); }
    if small.records.len != 1 { abort("small record count"); }
    let r = small.records[0];
    if r.destination != "Art/A" || r.source != "Tex/B.dds" || r.x1 != 1 || r.y1 != 2 || r.x2 != 3 || r.y2 != 4 { abort("small record"); }
    if small.warnings.len != 1 || !starts_with(small.warnings[0], "Malformed IDL line 3: ") { abort("small warning"); }
}
