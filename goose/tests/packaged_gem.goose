import std;
import os;
import base64;
import process from "../../tools/vendor/goose-test/process";
import formats from "../formats";
import testing from "../../tools/vendor/goose-test/testing";

fn test_offline_package_transaction(t: Test&) { verify_package(t); }

fn verify_package<T>(t: T&) {
    var exe: u8[>..] = [];
    if !env("PYPOE_TEST_NATIVE_PACKAGE_CLI", exe) {
        var repo: u8[>..] = [];
        if !env("PYPOE_TEST_REPO", repo) { t.fail("run via tools/goose-test"); return; }
        format(exe, repo, "/.cache/goose/pypoe");
    }
    let dir = t.sandbox();
    let client = str(dir, "/1.0.0.5.3"); let out = str(dir, "/output");
    // Reuse the disk-backed Prism client of gem_export_all_writes_one_audit.
    let pool = split(embed_file("fixtures/replay/files.b64"), '\n');
    var manifest: u8[>..] = []; t.truth(base64::decode(manifest, pool[132]));
    for line in split(manifest, '\n') {
        let n, path, ok = split_once(line, '\t'); if !ok || !starts_with(path, "1.0.0.5.3/") || n == "-" { continue; }
        let i, number = parse_int(n); t.truth(number);
        var buffer: u8[>..] = []; t.truth(base64::decode(buffer, pool[i]));
        t.write_fixture(dir, path, buffer);
    }
    // A real Bundles2 index resolves a valid, mixed-color BC3 cover. The
    // bundle is absent on the first attempt and must never be fetched.
    t.write_fixture(client, "Bundles2/_.index.bin", embed_file("fixtures/artwork/prism.index.bin"));
    let cmd:   const u8[:][11]  = [exe[..], "--offline", "--quiet", "gem", "package", "Prism", "--data-dir", client[..], "--output-dir", out[..], "--effect=Fire"];
    let noenv: const u8[:][>..] = []; let opt = ProcessOptions { cwd: dir, environment: noenv[..] };
    let stdout1, err1 = t.expect(cmd[..], opt, 1);
    t.equal(stdout1[..], ""); t.contains(err1[..], "Missing cached bundle"); t.is_false(is_dir(out), "partial package");
    var files: u8[>..] = []; t.truth(list_dir(dir, files)); for name in split(files, '\n') { t.is_false(starts_with(name, ".pypoe-"), "orphaned staging directory"); }
    t.write_fixture(client, "Bundles2/test.bundle.bin", embed_file("fixtures/artwork/prism.bundle.bin"));
    let mismatched: const u8[:][13] = [cmd[0], cmd[1], cmd[2], cmd[3], cmd[4], cmd[5], cmd[6], cmd[7], cmd[8], cmd[9], cmd[10], "--patch", "1.0.0.5.2"];
    let unused1, err2 = t.expect(mismatched[..], opt, 1);
    t.contains(err2[..], "1.0.0.5.3"); t.is_false(is_dir(out), "wrong patch was published");
    var probe = formats::Texture {};
    if starts_with(formats::decode_dds(probe, embed_file("fixtures/artwork/bc7.dds")), "DDS/PNG artwork requires") {
        let unused2, err3 = t.expect(cmd[..], opt, 1); t.contains(err3[..], "ImageMagick"); t.is_false(is_dir(out), "partial output without codec"); return;
    }
    let stdout2, err4 = t.expect(cmd[..], opt, 0);
    t.equal(stdout2[..], ""); t.contains(err4[..], "Review Prism (PrismFire)");
    t.file_equal(str(out, "/Prism.wiki"), embed_file("fixtures/artwork/Prism.wiki"));
    var doc: u8[>..] = []; t.truth(read_file(str(out, "/manifest.json"), doc));
    let expected = "{\"build\":\"1.0.0.5.3\",\"bundle_index_sha256\":\"3764211041ca618bd33dbe0ef331f87546e6701a3fab8934105bef15f2bddd27\",\"metadata_id\":\"Metadata/Items/Gems/SkillGemPrism\",\"gem_format\":\"numbered\",\"variants\":[{\"infobox\":\"Prism.wiki\",\"variant\":\"PrismFire\",\"effect\":\"Fire\",\"status\":\"review\",\"images\":[{\"file\":\"images/Prism skill cover.png\",\"game_path\":\"Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage/GemHoverImagePrism.dds\",\"role\":\"cover\",\"effect\":\"Fire\"}]}]}\n";
    t.equal(doc[..], expected);
    var png: u8[>..] = []; t.truth(read_file(str(out, "/images/Prism skill cover.png"), png));
    t.truth(starts_with(png, "\x89PNG\r\n\x1a\n")); t.equal(png[19], 7); t.equal(png[23], 5);
    let all_out = str(dir, "/all");
    let all: const u8[:][10] = [exe[..], "--offline", "--quiet", "gem", "package", "Prism", "--data-dir", client[..], "--output-dir", all_out[..]];
    let unused_all, all_err = t.expect(all[..], opt, 0);
    t.contains(all_err[..], "Review Prism (PrismFire)");
    // Native wiki rendering starts at 1% quality (f8263943), unlike the old
    // Python package's 0% lower endpoint. Preserve that intentional difference.
    var expected_cold: u8[>..] = [];
    format_replaced(expected_cold, embed_file("fixtures/artwork/Cold_ Prism.wiki"), "(0-5)% bonus damage", "(0.25-5)% bonus damage");
    t.file_equal(str(all_out, "/Cold_ Prism.wiki"), expected_cold[..]);
    t.file_equal(str(all_out, "/Prism.wiki"), embed_file("fixtures/artwork/Prism.wiki"));
    t.truth(file_exists(str(all_out, "/images/Cold_ Prism skill cover.png")));
    let unused3, err5 = t.expect(cmd[..], opt, 1); t.contains(err5[..], "already exists");
    t.file_equal(str(out, "/Prism.wiki"), embed_file("fixtures/artwork/Prism.wiki"));
}
