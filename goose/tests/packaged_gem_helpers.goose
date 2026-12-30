import std;
import os;
import base64;
import process;
import formats from "../formats";
import testing;

fn verify_package<T>(t: T&) {
    var exe: u8[>..] = [];
    if !env("PYPOE_TEST_NATIVE_PACKAGE_CLI", exe) {
        var repo: u8[>..] = [];
        if !env("PYPOE_TEST_REPO", repo) { t.check(false, "run via tools/goose-test"); return; }
        format(exe, repo, "/.cache/goose/pypoe");
    }
    let dir = t.temp_dir("", Scratch.Fresh);
    let client = str(dir, "/1.0.0.5.3"); let out = str(dir, "/output");
    // Reuse the disk-backed Prism client of gem_export_all_writes_one_audit.
    let pool = split(embed_file("fixtures/replay/files.b64"), '\n');
    var manifest: u8[>..] = []; t.check(base64::decode(manifest, pool[132]));
    for line in split(manifest, '\n') {
        let n, path, ok = split_once(line, '\t'); if !ok || !starts_with(path, "1.0.0.5.3/") || n == "-" { continue; }
        let i, number = parse_int(n); t.check(number);
        var buffer: u8[>..] = []; t.check(base64::decode(buffer, pool[i]));
        t.fixture(path, buffer, Scratch.At { dir });
    }
    // A real Bundles2 index resolves a valid, mixed-color BC3 cover. The
    // bundle is absent on the first attempt and must never be fetched.
    t.fixture("Bundles2/_.index.bin", embed_file("fixtures/artwork/prism.index.bin"), Scratch.At { client });
    let cmd:   const u8[:][11]  = [exe[..], "--offline", "--quiet", "gem", "package", "Prism", "--data-dir", client[..], "--output-dir", out[..], "--effect=Fire"];
    let noenv: const u8[:][>..] = []; let opt = ProcessOptions { cwd: dir, environment: noenv[..] };
    let _, stdout1, err1 = t.command(cmd[..], opt, Exit.Code { 1 });
    t.equal(stdout1[..], ""); t.check(find(err1[..], "Missing cached bundle") >= 0); t.check(!(is_dir(out)), "partial package");
    var files: u8[>..] = []; t.check(list_dir(dir, files)); for name in split(files, '\n') { t.check(!(starts_with(name, ".pypoe-")), "orphaned staging directory"); }
    t.fixture("Bundles2/test.bundle.bin", embed_file("fixtures/artwork/prism.bundle.bin"), Scratch.At { client });
    let mismatched: const u8[:][13] = [cmd[0], cmd[1], cmd[2], cmd[3], cmd[4], cmd[5], cmd[6], cmd[7], cmd[8], cmd[9], cmd[10], "--patch", "1.0.0.5.2"];
    let _, unused1, err2 = t.command(mismatched[..], opt, Exit.Code { 1 });
    t.check(find(err2[..], "1.0.0.5.3") >= 0); t.check(!(is_dir(out)), "wrong patch was published");
    var probe = formats::Texture {};
    if starts_with(formats::decode_dds(probe, embed_file("fixtures/artwork/bc7.dds")), "DDS/PNG artwork requires") {
        let _, unused2, err3 = t.command(cmd[..], opt, Exit.Code { 1 }); t.check(find(err3[..], "ImageMagick") >= 0); t.check(!(is_dir(out)), "partial output without codec"); return;
    }
    let _, stdout2, err4 = t.command(cmd[..], opt, Exit.Code { 0 });
    t.equal(stdout2[..], ""); t.check(find(err4[..], "Review Prism (PrismFire)") >= 0);
    t.file_bytes_equal(str(out, "/Prism.wiki"), embed_file("fixtures/artwork/Prism.wiki"));
    var doc: u8[>..] = []; t.check(read_file(str(out, "/manifest.json"), doc));
    let expected = "{\"build\":\"1.0.0.5.3\",\"bundle_index_sha256\":\"3764211041ca618bd33dbe0ef331f87546e6701a3fab8934105bef15f2bddd27\",\"metadata_id\":\"Metadata/Items/Gems/SkillGemPrism\",\"gem_format\":\"numbered\",\"variants\":[{\"infobox\":\"Prism.wiki\",\"variant\":\"PrismFire\",\"effect\":\"Fire\",\"status\":\"review\",\"images\":[{\"file\":\"images/Prism skill cover.png\",\"game_path\":\"Art/Textures/Interface/2D/2DArt/UIImages/InGame/SmartHover/GemHoverImage/GemHoverImagePrism.dds\",\"role\":\"cover\",\"effect\":\"Fire\"}]}]}\n";
    t.equal(doc[..], expected);
    var png: u8[>..] = []; t.check(read_file(str(out, "/images/Prism skill cover.png"), png));
    t.check(starts_with(png, "\x89PNG\r\n\x1a\n")); t.equal(png[19], 7); t.equal(png[23], 5);
    let all_out = str(dir, "/all");
    let all: const u8[:][10] = [exe[..], "--offline", "--quiet", "gem", "package", "Prism", "--data-dir", client[..], "--output-dir", all_out[..]];
    let _, unused_all, all_err = t.command(all[..], opt, Exit.Code { 0 });
    t.check(find(all_err[..], "Review Prism (PrismFire)") >= 0);
    // Native wiki rendering starts at 1% quality (f8263943), unlike the old
    // Python package's 0% lower endpoint. Preserve that intentional difference.
    var expected_cold: u8[>..] = [];
    format_replaced(expected_cold, embed_file("fixtures/artwork/Cold_ Prism.wiki"), "(0-5)% bonus damage", "(0.25-5)% bonus damage");
    t.file_bytes_equal(str(all_out, "/Cold_ Prism.wiki"), expected_cold[..]);
    t.file_bytes_equal(str(all_out, "/Prism.wiki"), embed_file("fixtures/artwork/Prism.wiki"));
    t.check(file_exists(str(all_out, "/images/Cold_ Prism skill cover.png")));
    let _, unused3, err5 = t.command(cmd[..], opt, Exit.Code { 1 }); t.check(find(err5[..], "already exists") >= 0);
    t.file_bytes_equal(str(out, "/Prism.wiki"), embed_file("fixtures/artwork/Prism.wiki"));
}
