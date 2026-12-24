namespace formats;
import std;
import binary;
import .paths;
import .idl;
import .mat;
import .passive_graph;
import .keyvalues;
import .object_stats;
import .stat_filters;
import .texture;

fn decode_utf16(raw: u8[:], out: u8[>..]&) -> bool {
    if raw.len % 2 != 0 { return false; }
    var pos = 0;
    var big = false;
    if raw.len >= 2 && raw[0] == 0xff && raw[1] == 0xfe { pos = 2; }
    else if raw.len >= 2 && raw[0] == 0xfe && raw[1] == 0xff { pos = 2; big = true; }
    while pos < raw.len {
        let a = if big { (raw[pos] as i64) * 256 + raw[pos + 1] } else { (raw[pos + 1] as i64) * 256 + raw[pos] };
        pos += 2;
        if a >= 0xd800 && a <= 0xdbff {
            if pos + 1 >= raw.len { return false; }
            let b = if big { (raw[pos] as i64) * 256 + raw[pos + 1] } else { (raw[pos + 1] as i64) * 256 + raw[pos] };
            if b < 0xdc00 || b > 0xdfff { return false; }
            pos += 2;
            push_utf8(out, 0x10000 + (a - 0xd800) * 1024 + (b - 0xdc00));
        } else if a >= 0xdc00 && a <= 0xdfff { return false; }
        else { push_utf8(out, a); }
    }
    return true;
}

fn encode_utf16le(text: u8[:], out: u8[>..]&, bom: bool) {
    if bom { out.push(0xff); out.push(0xfe); }
    each_utf8(text) { cp =>
        var n: i64 = cp;
        if n >= 0x10000 {
            let units = n - 0x10000;
            let hi = 0xd800 + (units >> 10);
            let lo = 0xdc00 + (units & 0x3ff);
            out.push((hi & 0xff) as u8); out.push((hi >> 8) as u8);
            out.push((lo & 0xff) as u8); out.push((lo >> 8) as u8);
        } else {
            out.push((n & 0xff) as u8); out.push((n >> 8) as u8);
        }
    };
}
