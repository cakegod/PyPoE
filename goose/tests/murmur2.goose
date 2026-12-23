import support from "../support";
import testing from "../../tools/vendor/goose-test/testing";

fn test_murmur2_64a(t: Test&) {
    var data: u8[>..] = [];
    for i in 16 { data.push((0xf0 + i) as u8); }
    let expected: u64[9] = [
        0x4CD57A230039C13D,
        0xD54BF3C8DB4AB626,
        0xF5A2C773863B7966,
        0x30EE6C4EFFF1BAC3,
        0xDB7A08C43C47DCDE,
        0x5C5F5B4C1DB200DE,
        0x98403810AE6B9E24,
        0x737FAA731688CC10,
        0x6694EB73D3CC6D1D,
    ];
    t.cases(expected.len) { i =>
        t.equal(support::murmur2_64a(data[..8 + i]), expected[i]);
    };
    t.equal(support::murmur2_64a(""), 0xF42A94E69CFF42FE);
    t.equal(support::murmur2_64a("\0", 0xFFFFFFFFFFFFFFFF), 0x69B8B619127C8FD4);
}
