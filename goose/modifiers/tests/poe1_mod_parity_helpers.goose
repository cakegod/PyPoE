import std;
import os;
import batchcheck from "../../batchcheck";
import testing;
import process;
import client_test from "../../tests/client_test";

fn required_field(t, page: u8[:], key: u8[:]) -> u8[>..] {
    var value = str(""); var hits = 0;
    for line in split(page, '\n') {
        if line.len == 0 || line[0] != '|' { continue; }
        let k, v, ok = split_once(line[1..], '=');
        if ok && trim(k) == key { value = str(trim(v)); hits++; }
    }
    { t.equal(hits, 1); }
    return value;
}
