namespace support;
import binary;

// MurmurHash64A, matching pypoe.support.murmur2.murmur2_64a.
fn murmur2_64a(data: const u8[:], seed: u64 = 0x1337B33F) -> u64 {
    let mix: u64 = 0xC6A4A7935BD1E995;
    var h = seed ^ (mix * (data.len as u64));
    let end = data.len - data.len % 8;
    var pos = 0;
    while pos < end {
        var word = binary::u64le(data, pos) * mix;
        word ^= word >> 47;
        word *= mix;
        h = (h ^ word) * mix;
        pos += 8;
    }
    if end < data.len {
        var tail: u64 = 0;
        for c, i in data[end..] { tail |= (c as u64) << (8 * i); }
        h = (h ^ tail) * mix;
    }
    h ^= h >> 47;
    h *= mix;
    return h ^ (h >> 47);
}
