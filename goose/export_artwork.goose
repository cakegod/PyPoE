import std;
import os;
import binary;
import dictionary;

// Keep the exact source filename until the chosen output representation is
// known: md5sum fingerprints the original client bytes, even an alias, while
// DDS and PNG follow aliases and unpack the top-level texture.
extern fn content_md5(bytes: const u8[:], out: u8[:]) -> i32;

fn artwork_md5(raw: u8[:]) -> u8[>..] {
    var digest: u8[16] = [0; 16];
    if content_md5(raw, digest[..]) == 0 { fail("The system digest provider does not support MD5 checksums."); }
    return hex_digest(digest);
}

fn resolve_dds<Load>(source: u8[:]) -> u8[>..] {
    var path = str(source); var seen = dictionary<const u8[:], bool> {}; var names: u8[>..] = [];
    for depth in 64 {
        if !storage::safe(path) { fail("Invalid DDS path."); }
        if seen.contains(path[..]) { fail(str("Cyclic DDS alias: ", path)); }
        seen.insert(retain(names, path), true);
        var raw: u8[>..] = []; Load(path[..], depth, raw);
        if starts_with(raw, "*") { path.clear(); path.append(raw[1..]); continue; }
        if starts_with(raw, "DDS ") { return raw; }
        var expanded: u8[>..] = []; let size, ok = binary::read_u32le(raw, 0);
        if !ok || !storage::brotli(raw[4..], size, expanded) || !starts_with(expanded, "DDS ") { fail(str("Invalid brotli DDS: ", path)); }
        return expanded;
    }
    fail("Too many DDS aliases."); return str("");
}

fn source_art(root: u8[:], path: u8[:], raw: u8[>..]&) {
    if !storage::safe(path) || !storage::extract(root, path, raw) { fail(str("Cannot read ", path)); }
}

fn dds(root: u8[:], source: u8[:]) -> u8[>..] {
    return resolve_dds(source) { path, depth, out => source_art(root, path, out); };
}

// Pillow crop((0,0,width,height)) copies from the top left and pads out-of-
// bounds pixels with transparent black when the normalized source is RGBA.
fn crop_art(src: formats::Texture&, out: formats::Texture&) {
    let width = out.w; let height = out.h;
    out.rgba.resize(width * height * 4, 0);
    let len = min(width, src.w) * 4;
    for y in min(height, src.h) { for x in len { out.rgba[y * width * 4 + x] = src.rgba[y * src.w * 4 + x]; } }
}

// Accumulate straight-alpha colour at seven extra fractional bits, rounding
// at the two original compositing steps rather than after all three layers.
fn over_pixel(dst: u8[4], src: u8[4]) -> u8[4] {
    if src[3] == 0 { return dst; }
    let a: i64 = src[3];
    let rem = dst[3] * (255 - a); let total = a * 255 + rem;
    let sc = a * 255 * 255 * 128 / total; let dc = 255 * 128 - sc;
    fn div255(x: i64) -> i64 { return ((x >> 8) + x) >> 8; }
    var out: u8[4] = [0; 4];
    for i in 3 { out[i] = (div255(src[i] * sc + dst[i] * dc + 128 * 128) >> 7) as u8; }
    out[3] = div255(total + 128) as u8; return out;
}

fn flask_art(tex: formats::Texture&, out: formats::Texture&) {
    let width = out.w; let height = out.h;
    out.rgba.resize(width * height * 4, 0);
    for y in min(tex.h, height) { for x in min(tex.w, width) {
        fn layer(n: i64) -> u8[4] {
            var c: u8[4] = [0; 4]; let px = x + n * width;
            if px < tex.w { let at = (y * tex.w + px) * 4; for i in 4 { c[i] = tex.rgba[at + i]; } }
            return c;
        }
        let color = over_pixel(layer(1), over_pixel(layer(2), layer(0)));
        let at = (y * width + x) * 4; for i in 4 { out.rgba[at + i] = color[i]; }
    } }
}

// Build every file before publishing the drafts. stage_root cleanup runs on
// failures as well, so unreadable/unsupported image data cannot publish a
// subset of the requested files.
fn prepare_art(root: u8[:], imgs: Drafts&, target: u8[:], format: u8[:]) -> u8[>..] {
    let dir = stage_root(target);
    var paths: const u8[:][>..] = []; for image in imgs.pages { paths.push(image.body); }
    var cache = storage::BlockCache { root };
    var index = storage::Index { cache: cache };
    if !storage::index_data(root, paths[..], index) { fail("Cannot read artwork index."); }
    // Multiple wiki labels can refer to the same asset. Reuse identical staged
    // output, not its memory or inode, so the resulting files stay independent.
    var emitted = dictionary<const u8[:], const u8[:]> {}; var keys: u8[>..] = [];
    for image in imgs.pages {
        if !ends_with(image.label, ".dds") || contains(image.label, '/') || !storage::safe(image.body) { fail("Invalid exported artwork filename or path."); }
        let base = image.label[..image.label.len - 4];
        let dest = str(dir, "/", base, ".", format);
        if file_exists(dest) { fail(str("Duplicate artwork file: ", image.label)); }
        let key = str(image.body, "\0", if format == "png" { image.out } else { "" });
        let previous = emitted.get(key);
        if previous {
            var bytes: u8[>..] = [];
            if !read_file(previous, bytes) || !write_file(dest, bytes) { fail(str("Cannot copy staged artwork: ", base)); }
            continue;
        }
        emitted.insert(retain(keys, key), retain(keys, dest));
        fn first(raw: u8[>..]&) {
            if !storage::load(root, image.body, index, raw) { fail(str("Cannot read ", image.body)); }
        }
        if format == "md5sum" {
            var raw: u8[>..] = []; first(raw);
            if !write_file(dest, artwork_md5(raw)) { fail(str("Cannot write artwork checksum: ", base)); }
            continue;
        }
        let raw = resolve_dds(image.body) { path, depth, out =>
            if depth == 0 { first(out); }
            else if index.entries.get(storage::key(path, index.seed)) {
                if !storage::load(root, path, index, out) { fail(str("Cannot read ", path)); }
            } else { source_art(root, path, out); }
        };
        if format == "dds" {
            if !write_file(dest, raw) { fail(str("Cannot write DDS: ", base)); }
            continue;
        }
        if format != "png" { fail("Unsupported artwork format."); }
        var tex = formats::Texture {};
        let err = formats::decode_dds(tex, raw); if err.len > 0 { fail(str(err, ": ", image.body)); }
        let mode = image.out;
        var transformed = formats::Texture {}; var result: formats::Texture& = tex;
        if mode == "atlas" { transformed.w = 78; transformed.h = 78; crop_art(tex, transformed); result .= transformed; }
        else if mode == "flask1" || mode == "flask2" {
            transformed.w = if mode == "flask1" { 78 } else { 105 };
            transformed.h = if mode == "flask1" { 156 } else { 212 };
            flask_art(tex, transformed); result .= transformed;
        }
        else if mode == "item1" || mode == "item2" {
            let limit = if mode == "item1" { 312 } else { 420 };
            if max(tex.w, tex.h) > limit { fail(str("Native inventory PNG resizing is not supported for ", image.label, "; use dds or md5sum.")); }
        } else if mode.len > 0 { fail(str("Native PNG composition is not supported for ", image.label, "; use dds or md5sum.")); }
        let saved = formats::write_png(result, dest); if saved.len > 0 { fail(str(saved, ": ", base)); }
    }
    return dir;
}

fn publish_art(stage: u8[:], target: u8[:], count: i64, quiet: bool) {
    if publish_new(terminated(stage), terminated(target)) != 0 { fail(str("Cannot publish artwork to ", target)); }
    cleanup_tables();
    if !quiet { write_stderr(str("Saved ", count, if count == 1 { " file in " } else { " files in " }, target, "\n")); }
}
