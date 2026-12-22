import std;
import binary;
root struct Fake { data: u8[>..] = [], payload: u8[>..] = [], width: i64 = 0, count: i64 = 0 }

fn fake_init(f: Fake&, width: i64) {
    f.data.clear(); f.payload.clear(); f.count = 0; f.width = width;
    binary::write_u32le(f.data, 0);
    for i in 8 { f.payload.push(0xBB); }
}

fn fake_row(f: Fake&) {
    for i in f.width { f.data.push(0); }
    f.count++;
}

fn put_u64(data: u8[:], at: i64, value: i64) {
    var v = value as u64;
    for j in 8 { data[at + j] = (v & 0xff) as u8; v >>= 8; }
}

fn put_u32(data: u8[:], at: i64, value: i64) {
    var v = value as! u64;
    for j in 4 { data[at + j] = (v & 0xff) as u8; v >>= 8; }
}

fn fake_text(f: Fake&, row: i64, offset: i64, text: u8[:]) {
    let off = f.payload.len;
    each_utf8(text) { cp =>
        if cp <= 0xffff { binary::write_u16le(f.payload, cp as u16); }
        else {
            let n = cp - 0x10000;
            binary::write_u16le(f.payload, (0xd800 + (n >> 10)) as u16);
            binary::write_u16le(f.payload, (0xdc00 + (n & 1023)) as u16);
        }
    };
    for j in 4 { f.payload.push(0); }
    put_u64(f.data[..], 4 + row * f.width + offset, off);
}

fn fake_ref(f: Fake&, row: i64, offset: i64, value: i64) {
    put_u64(f.data[..], 4 + row * f.width + offset, value);
}

fn fake_int(f: Fake&, row: i64, offset: i64, value: i64) {
    put_u32(f.data[..], 4 + row * f.width + offset, value);
}

fn fake_finish(f: Fake&) {
    put_u32(f.data[..], 0, f.count);
    f.data.append(f.payload);
}
fn put(out: u8[>..]&, value: i64) { binary::write_u32le(out, value as u32); }
// Each raw Kraken block has a two-byte prefix. The index's nested path
// bundle is a plain block; only the outer container gets decompressed.
fn bundle(out: u8[>..]&, data: u8[:], stored: bool = true) {
    let count = (data.len + 255) / 256;
    let prefix = if stored { 2 } else { 0 };
    let packed = data.len + prefix * count;
    for v in [data.len, packed, 48 + 4 * count, 8, 0, data.len, 0, packed, 0, count, 256] { put(out, v); }
    out.push_n(0, 16);
    for i in count { put(out, min(256, data.len - i * 256) + prefix); }
    for i in count {
        if stored { out.push(0x4c); out.push(6); }
        out.append(data[i * 256..min(data.len, (i + 1) * 256)]);
    }
}
