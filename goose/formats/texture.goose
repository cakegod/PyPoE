namespace formats;
import std;
import binary;

extern fn unpack_texture(dds: const u8[:], w: i64, h: i64, pixels: u8[:]) -> i32;
extern fn save_texture_png(pixels: const u8[:], w: i64, h: i64, path: const u8[:]) -> i32;

root struct Texture { w: i64 = 0, h: i64 = 0, rgba: u8[>..] = [] }

fn decode_dds(t: Texture&, dds: u8[:]) -> const u8[:] {
    if dds.len < 128 || !starts_with(dds, "DDS ") || binary::u32le(dds, 4) != 124
        || binary::u32le(dds, 76) != 32 { return "Invalid DDS header"; }
    let h: i64 = binary::u32le(dds, 12); let w: i64 = binary::u32le(dds, 16);
    if w < 1 || h < 1 || w > 16384 || h > 16384 || w * h > 33554432 { return "Invalid DDS dimensions"; }
    t.w = w; t.h = h; t.rgba.clear();
    let code = dds[84..88];
    let extended = code == "DX10";
    if extended && dds.len < 148 { return "Incomplete DDS DX10 header"; }
    let typ = if extended { binary::u32le(dds, 128) } else { 0 };
    let block_size = if code == "DXT1" || (extended && (typ == 71 || typ == 72 || typ == 80 || typ == 81)) { 8 }
        else if code == "DXT3" || code == "DXT4" || code == "DXT5" ||
            (extended && (typ == 74 || typ == 75 || typ == 77 || typ == 78 || typ == 83 || typ == 84 || typ == 98 || typ == 99)) { 16 } else { 0 };
    if block_size > 0 && ((w + 3) / 4) * ((h + 3) / 4) * block_size > dds.len - (if extended { 148 } else { 128 }) {
        return "Incomplete DDS pixel data";
    }
    if extended && (typ == 49 || typ == 87 || typ == 88) {
        let n = if typ == 49 { 2 } else { 4 };
        let pitch: i64 = if (binary::u32le(dds, 8) & 8) != 0 { binary::u32le(dds, 20) } else { 0 };
        let stride = max(w * n, pitch);
        if stride * h > dds.len - 148 { return "Incomplete DDS pixel data"; }
        for y in h { for x in w {
            let at = 148 + y * stride + x * n;
            if typ == 49 {
                t.rgba.push(dds[at]); t.rgba.push(dds[at + 1]); t.rgba.push(0); t.rgba.push(255);
            } else {
                t.rgba.push(dds[at + 2]); t.rgba.push(dds[at + 1]); t.rgba.push(dds[at]); t.rgba.push(if typ == 87 { dds[at + 3] } else { 255 });
            }
        } }
        return "";
    }
    // Never un-premultiply DXT4 or apply an sRGB transfer to stored bytes.
    // The historical exporter decodes these identically to DXT5 / BC1..3 UNORM.
    var normal: u8[>..] = [];
    if code == "DXT4" || (extended && (typ == 72 || typ == 75 || typ == 78 || typ == 99)) {
        normal.append(dds);
        if code == "DXT4" { normal[87] = '5'; } else { normal[128] = (typ - 1) as u8; }
    }
    let data: const u8[:] = if normal.len > 0 { normal[..] } else { dds };
    t.rgba.resize(w * h * 4, 0);
    let status = unpack_texture(data, w, h, t.rgba[..]);
    return if status < 0 { "DDS/PNG artwork requires the ImageMagick 7 MagickWand library" }
        else if status == 0 { "Invalid or unsupported DDS texture" } else { "" };
}

fn write_png(t: Texture&, target: u8[:]) -> const u8[:] {
    var path = str(target); path.push(0);
    let status = save_texture_png(t.rgba[..], t.w, t.h, path[..]);
    return if status < 0 { "DDS/PNG artwork requires the ImageMagick 7 MagickWand library" }
        else if status == 0 { "Cannot write PNG texture" } else { "" };
}
