import os;
import std;
import testing from "../../tools/vendor/goose-test/testing";
import process from "../../tools/vendor/goose-test/process";

fn test_widowhail_export(t: Test&) {
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.fail("PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    let exe = str(repo, "/.cache/goose/pypoe");
    let prefix = ["--offline", "unique", "export", "Widowhail"];
    var argv: (const u8[:])[>..] = [exe[..]];
    for arg in prefix { argv.push(arg); }
    let text, _ = t.expect(argv[..], ProcessOptions { cwd: repo, limit: 262144 });
    let draft = starts_with(text, "{{Item\n|name = Widowhail\n") && ends_with(text, "}}\n");
    if !draft { t.fail("expected one Widowhail item draft"); }
    t.truth(draft);
    for field in ["|base_item = Crude Bow\n", "|rarity_id = unique\n", "|explicit1_text = (150-250)% increased bonuses gained from Equipped Quiver\n"] {
        t.contains(text, field);
    }
}
