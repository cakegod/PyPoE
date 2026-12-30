import formats from "../formats";
import std;
import testing;

fn parse(text: u8[:], file: formats::StatFilters&) -> u8[>..] {
    var data: u8[>..] = [];
    formats::encode_utf16le(text, data, true);
    return formats::read_filters(data, file);
}

fn invalid<T>(t: T&, text: u8[:], expected: u8[:]) {
    var file = formats::StatFilters {};
    let error = parse(text, file);
    {
        t.starts_with(error, expected);
        t.equal(file.skills.count, 0);
        t.equal(file.groups.count, 0);
    }
}
