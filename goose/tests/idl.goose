import formats from "../formats";
import std;
import os;
import testing from "../../tools/vendor/goose-test/testing";

fn test_idl_read(t: Test&) {
    var raw: u8[>..] = [];
    t.truth(read_file("tests/unit/game/formats/fixtures/test.idl", raw));
    var file = formats::IdlFile {};
    t.truth(formats::parse_idl(raw, file));
    t.equal(file.records.len, 3);
    let destinations = ["Art/2DArt/Test1", "Art/2DArt/Test2", "Art/2DArt/Test3"];
    let coords = [[0, 0, 1, 1], [1, 0, 2, 1], [0, 1, 2, 2]];
    for record, i in file.records {
        t.equal(record.destination, destinations[i]);
        t.equal(record.source, "Art/Textures/Test.dds");
        for value, j in [record.x1, record.y1, record.x2, record.y2] {
            t.equal(value, coords[i][j]);
        }
        t.equal(formats::idl_width(record), coords[i][2] - coords[i][0]);
        t.equal(formats::idl_height(record), coords[i][3] - coords[i][1]);
    }
    t.equal(file.sources.len, 1);
    let extra = formats::IdlRecord { "Art/2DArt/Extra", "Art/Textures/Test.dds", 0, 2, 3, 3 };
    for i in 3 {
        let record = formats::IdlRecord { destinations[i], "Art/Textures/Test.dds", coords[i][0], coords[i][1], coords[i][2], coords[i][3] };
        t.equal(record.destination, destinations[i]);
        t.equal(record.source, "Art/Textures/Test.dds");
        t.equal(record.x1, coords[i][0]);
        t.equal(record.y1, coords[i][1]);
        t.equal(record.x2, coords[i][2]);
        t.equal(record.y2, coords[i][3]);
        let same = record;
        let copy_record = formats::IdlRecord { destinations[i], "Art/Textures/Test.dds", coords[i][0], coords[i][1], coords[i][2], coords[i][3] };
        t.truth(record == same);
        t.truth(record == copy_record);
        t.truth(record != extra);
    }
    t.equal(file.warnings.len, 7);
    t.starts_with(file.warnings[0], "Malformed IDL line 2: ");
    t.equal(file.warnings[6], "Malformed IDL line 13: 'garbage data'");
}

fn test_idl_write_and_extend(t: Test&) {
    var raw: u8[>..] = [];
    t.truth(read_file("tests/unit/game/formats/fixtures/test.idl", raw));
    var file = formats::IdlFile {};
    t.truth(formats::parse_idl(raw, file));
    let destinations = ["Art/2DArt/Test1", "Art/2DArt/Test2", "Art/2DArt/Test3"];
    let coords = [[0, 0, 1, 1], [1, 0, 2, 1], [0, 1, 2, 2]];
    let extra = formats::IdlRecord { "Art/2DArt/Extra", "Art/Textures/Test.dds", 0, 2, 3, 3 };

    var write_file_data = formats::IdlFile {};
    write_file_data.records.push(formats::IdlRecord { "Art/2DArt/Test1", "Art/Textures/Test.dds", 0, 0, 1, 1 });
    write_file_data.records.push(formats::IdlRecord { "Art/2DArt/Test2", "Art/Textures/Test.dds", 1, 0, 2, 1 });
    write_file_data.records.push(formats::IdlRecord { "Art/2DArt/Test3", "Art/Textures/Test.dds", 0, 1, 2, 2 });
    var out: u8[>..] = [];
    formats::write_idl(write_file_data, out);
    var expected: u8[>..] = [];
    t.truth(read_file("tests/unit/game/formats/fixtures/test_write.idl", expected));
    t.bytes_equal(out, expected);

    let combined = formats::IdlFile {};
    t.equal(combined.records.len, 0);
    combined.records.push(extra);
    combined.records.append(file.records);
    t.equal(combined.records.len, 4);
    t.truth(combined.records[0] == extra);
    t.truth(combined.records[1..] == file.records);
    let streamed = formats::IdlFile {};
    t.truth(formats::parse_idl(out, streamed));
    t.equal(out, expected);
    t.equal(streamed.records.len, file.records.len);
    for r, i in streamed.records { t.truth(formats::same_record(r, file.records[i])); }
    for stop in [0, 1, 2] {
        let records = formats::IdlFile {};
        records.records.push(extra);
        let ok = formats::extend_idl(records, file.records) { record, i => i != stop };
        t.truth(!ok);
        t.equal(records.records.len, 1);
        t.truth(records.records[0] == extra);
    }
    let committed = formats::extend_idl(combined, file.records) { record, i => true };
    t.truth(committed);
    t.equal(combined.records.len, 7);
}

fn test_idl_small(t: Test&) {
    let source = "// comment\n\"Art/A\" \"Tex/B.dds\" 1 2 3 4\ngarbage\n";
    var encoded: u8[>..] = [];
    formats::encode_utf16le(source, encoded, true);
    var small = formats::IdlFile {};
    t.truth(formats::parse_idl(encoded, small));
    t.equal(small.records.len, 1);
    let r = small.records[0];
    t.equal(r.destination, "Art/A");
    t.equal(r.source, "Tex/B.dds");
    t.equal(r.x1, 1);
    t.equal(r.y1, 2);
    t.equal(r.x2, 3);
    t.equal(r.y2, 4);
    t.equal(small.warnings.len, 1);
    t.starts_with(small.warnings[0], "Malformed IDL line 3: ");
}
