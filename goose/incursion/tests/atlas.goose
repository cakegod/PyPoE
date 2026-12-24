import std;
import icons from "..";
import formats from "../../formats";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_room_icon_stem_only_removes_the_leading_client_folder(t: Test&) {
    let prefix = "Art/2DArt/UIImages/InGame/Incursion/Rooms/";
    t.equal(room_icon(str(prefix, "Palace")), "Palace");
    t.equal(room_icon(str(prefix, "Sub/Room.dds")), "Sub/Room.dds");
    t.equal(room_icon("custom/Palace"), "custom/Palace");
    t.equal(room_icon(prefix), "");
    let suffix = str("prefix/", prefix, "Palace"); t.equal(room_icon(suffix), suffix);
}
fn test_room_image_preserves_python_origin_row_stride_and_alpha(t: Test&) {
    var image = formats::Texture { 4, 3 };
    for y in 3 { for x in 4 {
        image.rgba.append([x as u8, y as u8, (x + 10 * y) as u8, (255 - 30 * x - 5 * y) as u8]);
    } }
    let rect = formats::IdlRecord { "", "", 1, 1, 3, 3 }; var out = formats::Texture {};
    t.equal(room_image(image, rect, out), ""); t.equal(out.w, 2); t.equal(out.h, 2);
    // Exact bytes returned by the existing Python room_image with this atlas.
    let expected: u8[16] = [1, 1, 11, 220, 2, 1, 12, 190, 1, 2, 21, 215, 2, 2, 22, 185];
    t.bytes_equal(out.rgba[..], expected[..]);
    let invalid = [formats::IdlRecord { "", "", -1, 0, 1, 1 }, formats::IdlRecord { "", "", 0, 0, 0, 1 },
                formats::IdlRecord { "", "", 1, 1, 2, 1 }, formats::IdlRecord { "", "", 1, 1, 5, 2 },
                formats::IdlRecord { "", "", 0, 1, 1, 4 }];
    for i in invalid.len { let bad = invalid[i];
        t.contains(room_image(image, bad, out), "outside"); t.bytes_equal(out.rgba[..], expected[..]);
    }
    image.h = 4;
    t.contains(room_image(image, rect, out), "Invalid"); t.bytes_equal(out.rgba[..], expected[..]);
}
fn test_python_room_review_fixture_rectangle(t: Test&) {
    // Same 18x30 RGBA atlas and Palace IDL rectangle as the Python review/export parity case.
    var image = formats::Texture { 18, 30 }; image.rgba.push_n(0, 18 * 30 * 4);
    for y in 14 { for x in 11 {
        let off = ((y + 2) * 18 + x + 1) * 4; image.rgba[off] = 255; image.rgba[off + 3] = 255;
    } }
    let palace = formats::IdlRecord { "Palace", "Art/Atlas.dds", 1, 2, 12, 16 };
    var out = formats::Texture {}; t.equal(room_image(image, palace, out), "");
    t.equal(out.w, 11); t.equal(out.h, 14);
    var red: u8[>..] = []; for i in 11 * 14 { red.append([255, 0, 0, 255]); }
    t.bytes_equal(out.rgba[..], red[..]);
}
