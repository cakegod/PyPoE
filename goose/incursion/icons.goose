import std;

fn room_icon(path: u8[:]) -> u8[:] {
    let prefix = "Art/2DArt/UIImages/InGame/Incursion/Rooms/";
    return if starts_with(path, prefix) { path[prefix.len..] } else { path };
}

// IDL endpoints are exclusive. Unlike generic artwork padding, a room icon
// outside its atlas is invalid. Don't change the output on validation failure.
fn room_image(atlas: formats::Texture&, rect: formats::IdlRecord, out: formats::Texture&) -> const u8[:] {
    let bytes = atlas.rgba.len;
    if atlas.w <= 0 || atlas.h <= 0 || bytes % 4 != 0 ||
       (bytes / 4) % atlas.w != 0 || (bytes / 4) / atlas.w != atlas.h { return "Invalid room icon atlas"; }
    if rect.x1 < 0 || rect.y1 < 0 || rect.x2 <= rect.x1 || rect.y2 <= rect.y1 ||
       rect.x2 > atlas.w || rect.y2 > atlas.h { return "Icon crop is outside the room atlas"; }
    let width = rect.x2 - rect.x1; let height = rect.y2 - rect.y1;
    var pixels: u8[>..] = [];
    for y in height {
        let start = ((rect.y1 + y) * atlas.w + rect.x1) * 4;
        pixels.append(atlas.rgba[start..start + width * 4]);
    }
    out.w = width; out.h = height; out.rgba.clear(); out.rgba.append(pixels[..]);
    return "";
}
