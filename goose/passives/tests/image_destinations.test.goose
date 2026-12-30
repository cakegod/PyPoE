import std;
import os;
import testing;
import process;

// This named, exportable row has no icon in the pinned client.
fn no_icon_validates_destinations_before_writing_drafts(t: Test&) {
    var root = str(""); var repo = str("");
    if !env("PYPOE_TEST_POE2_10122", root) || root.len == 0 { t.omit(Omit.Skip, "requires offline PoE 2 build 1.0.1.2.2"); return; }
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.check(false, "run tools/goose-test"); }
    let exe = str(repo, "/.cache/goose/pypoe"); let dir = t.temp_dir("", Scratch.Fresh);
    fn run(images: u8[:], output: u8[:], status: i64) -> u8[>..], u8[>..] {
        var args: (const u8[:])[>..] = [exe[..], "--offline", "--quiet", "passive", "export", "--game", "2", "--data-dir", root[..], "--language", "English",
                    "--id", "oracle_solo_commander_mastery_", "--images-dir", images, "--output", output];
        let _, expect_out, expect_err = t.command(args[..], ProcessOptions { cwd: dir }, Exit.Code { status }); return expect_out, expect_err;
    }
    t.fixture("occupied/keep", "untouched", Scratch.At { dir });
    let conflict, err = run("occupied", "draft.wiki", 1);
    t.equal((conflict).len, 0); t.check(find(err, "already exists") >= 0); t.check(!(file_exists(str(dir, "/draft.wiki"))));
    let nested, nested_err = run("draft.wiki/images", "draft.wiki", 1);
    t.equal((nested).len, 0); t.check(find(nested_err, "separate") >= 0); t.check(!(file_exists(str(dir, "/draft.wiki"))));
    let mixed, mixed_err = run(str(dir, "/aliased/images"), "aliased", 1);
    t.equal((mixed).len, 0); t.check(find(mixed_err, "separate") >= 0); t.check(!(file_exists(str(dir, "/aliased"))));
    let draft, warning = run("fresh", "-", 0);
    t.check(find(draft, "oracle_solo_commander_mastery_") >= 0); t.check(find(warning, "No passive icon") >= 0);
    var files = str(""); t.check(list_dir(str(dir, "/fresh"), files)); t.equal((files).len, 0);
}
