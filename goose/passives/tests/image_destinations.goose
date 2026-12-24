import std;
import os;
import testing from "../../../tools/vendor/goose-test/testing";
import process from "../../../tools/vendor/goose-test/process";

// This named, exportable row has no icon in the pinned client.
fn test_no_icon_validates_destinations_before_writing_drafts(t: Test&) {
    var root = str(""); var repo = str("");
    if !env("PYPOE_TEST_POE2_10122", root) || root.len == 0 { t.skip("requires offline PoE 2 build 1.0.1.2.2"); return; }
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.fail("run tools/goose-test"); }
    let exe = str(repo, "/.cache/goose/pypoe"); let dir = t.sandbox();
    fn run(images: u8[:], output: u8[:], status: i64) -> u8[>..], u8[>..] {
        var args: (const u8[:])[>..] = [exe[..], "--offline", "--quiet", "passive", "export", "--game", "2", "--data-dir", root[..], "--language", "English",
                    "--id", "oracle_solo_commander_mastery_", "--images-dir", images, "--output", output];
        return t.expect(args[..], ProcessOptions { cwd: dir }, status);
    }
    t.write_fixture(dir, "occupied/keep", "untouched");
    let conflict, err = run("occupied", "draft.wiki", 1);
    t.empty(conflict); t.contains(err, "already exists"); t.is_false(file_exists(str(dir, "/draft.wiki")));
    let nested, nested_err = run("draft.wiki/images", "draft.wiki", 1);
    t.empty(nested); t.contains(nested_err, "separate"); t.is_false(file_exists(str(dir, "/draft.wiki")));
    let mixed, mixed_err = run(str(dir, "/aliased/images"), "aliased", 1);
    t.empty(mixed); t.contains(mixed_err, "separate"); t.is_false(file_exists(str(dir, "/aliased")));
    let draft, warning = run("fresh", "-", 0);
    t.contains(draft, "oracle_solo_commander_mastery_"); t.contains(warning, "No passive icon");
    var files = str(""); t.truth(list_dir(str(dir, "/fresh"), files)); t.empty(files);
}
