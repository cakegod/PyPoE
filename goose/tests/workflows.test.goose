import std;
import os;
import testing;
import process;
import .workflows_helpers;

fn guide(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    guide(s);
}
fn settings(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    settings(s);
}
fn terminal(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    terminal(s);
}
fn navigation(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    navigation(s);
}
fn baselines(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    baselines(s);
}
fn split_exports(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    split_exports(s);
}
fn local_items(t: Test&) {
    var client: u8[>..] = [];
    if !env("PYPOE_TEST_CLIENT", client) || client.len == 0 {
        t.omit(Omit.Skip, "set PYPOE_TEST_CLIENT to a PoE 1 client directory to run the 45 local PoE 1 item exports");
    }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    local_items(s, client);
}

fn browser_options(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for args in ["--data-dir", "--patch|1.2.3", "--language|German", "--html|--no-open", "--data-dir|--html"] {
        let out, err = s.run(str("web|", args), 2);
        t.equal((out).len, 0);
        t.check(find(err, "Usage: pypoe web") >= 0);
    }
}

fn guided_gem(t: Test&) {
    var roots: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 {
        t.omit(Omit.Skip, "set PYPOE_TEST_POE2_CLIENT to a local English build for guided gem export");
        return;
    }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    let lines = split(roots, '\n');
    let client = trim(lines[0]);
    let opts = str("|--data-dir|", client, "|Ice Nova");
    let expected, log = s.run(str("--offline|gem|export", opts));
    s.setup("draft.wiki", "Keep this");
    let dir = s.folder();
    let draft, err = s.run(str("--offline|start|gem", opts), 0, "draft.wiki\n-\n");
    t.check(find(err, "already exists") >= 0);
    t.check(find(draft, "Ice Nova") >= 0);
    t.equal(draft, expected);
    t.equal(load(t, str(dir, "/draft.wiki")), "Keep this");
}

fn workspace(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    s.setup(".cache/pypoe2/1.0.2/Bundles2/_.index.bin", "index");
    s.setup(".cache/pypoe2/1.0.3/manifest.json", "{}");
    s.setup(".cache/pypoe2/.workspace", "1.0.2");
    let builds, err = s.run("web-worker|list");
    t.check(find(builds, "\"1.0.2\"") >= 0);
    t.check(find(builds, "\"1.0.3\"") >= 0); // Manifest-only builds must be selectable for repair.
    t.check(find(builds, "\"saved\":\"1.0.2\"") >= 0);
    s.setup(".cache/pypoe2/1.0.2/Bundles2/_.index.bin", "index");
    let saved = str(s.folder(), "/.cache/pypoe2/.workspace");
    let written, save_error = s.run("web-worker|save/1.0.2");
    t.equal(load(t, saved)[..], "1.0.2");
    s.setup(".cache/pypoe2/.workspace", "1.0.2");
    let preference = str(s.folder(), "/.cache/pypoe2/.workspace");
    let cleared, clear_error = s.run("web-worker|forget");
    t.check(!file_exists(preference));
    for action in ["open/../3", "open/1.2", "install/1.2#", "install/1..2", "save/1.0.3"] {
        let empty, error = s.run(str("web-worker|", action), 1);
        t.equal((empty).len, 0);
    }
    s.setup(".cache/pypoe2/1.2/test", "original");
    let path = str(s.folder(), "/.cache/pypoe2/1.2/test");
    let empty, error = s.run("web-worker|install/1.2", 1);
    t.check(find(error, "already exists") >= 0);
    t.equal(load(t, path)[..], "original");
}

fn build_management(t: Test&) {
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for options in ["--force|--offline", "--latest|--patch|1.2", "--force=false", "--latest=false", "--table| ", "--patch|../1.2", "extra"] {
        let out, err = s.run(str("build|download|", options), 2);
        t.equal((out).len, 0);
    }
    s.setup(".cache/pypoe/3.2/manifest.json", "{}");
    s.setup(".cache/pypoe2/1.2/Bundles2/_.index.bin", "index");
    let listing, err = s.run("web-worker|1/list");
    t.check(find(listing, "\"3.2\"") >= 0);
    t.check(find(listing, "1.2") < 0);
    for action in ["1/open/3.2", "1/save/3.2", "3/list", "1/repair/../1", "1/repair/3.2", "1/install/3.2/.."] {
        let empty, error = s.run(str("web-worker|", action), 1);
        t.equal((empty).len, 0);
    }
    s.setup(".cache/pypoe/3.2/manifest.json", "{}");
    let incomplete, error = s.run("web-worker|1/verify/3.2");
    t.equal(trim(incomplete), "0");
}

fn modifier_drafts(t: Test&) {
    var roots = str("");
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 { t.omit(Omit.Skip, "Set PYPOE_TEST_POE2_CLIENT to a local PoE 2 build"); return; }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for root in split(roots, '\n') {
        if root.len == 0 { continue; }
        let cmd = str("--offline|mod|export|--language|English|--data-dir|", root, "|");
        let draft, review = s.run(str(cmd, "--id|LocalIncreasedPhysicalDamagePercent1|--id|BucklerImplicitDisplayParry1",
            "|--id|DarkshrineDrop5RareClaws|--id|MapAbyssPackUnionofSouls|--id|ExpeditionMonsterModRuneArcane|--id|Strength1"));
        t.check(find(draft, "(40-49)% increased [[Physical]] Damage") >= 0);
        t.check(find(draft, "= ParryPlayer") >= 0);
        t.check(find(draft, "5 additional Rare Claws (Hidden)") >= 0);
        t.check(find(draft, "22% more Pack size") >= 0);
        t.check(find(draft, "20% more [[Waystone]]s") >= 0);
        t.check(find(draft, "= archnemesis_arcane_enchanted") >= 0);
        t.check(find(draft, "+(5-8) to [[Strength]]") >= 0);
        t.check(find(review, "Review ") < 0);
    }
}

fn passive_drafts(t: Test&) {
    var roots = str("");
    if !env("PYPOE_TEST_POE2_CLIENT", roots) || roots.len == 0 { t.omit(Omit.Skip, "Set PYPOE_TEST_POE2_CLIENT to a local PoE 2 build"); return; }
    let repo = project_root(t);
    var s = Suite { test: t, repo: repo[..] };
    for root in split(roots, '\n') {
        if root.len == 0 { continue; }
        let cmd = str("--offline|passive|export|--language|English|--data-dir|", root, "|");
        let draft, review = s.run(str(cmd, "--id|attributes1|--id|attributes87|--id|buckler1|--id|duelist47|--id|generic_attribute_strength"));
        t.check(find(draft, "= attributes1\n") >= 0);
        t.check(find(draft, "|tree1_connections") >= 0);
        t.check(find(review, "Review passive_skill_attributes87.txt · Passive is absent") >= 0);
        t.check(find(review, "but has no stat ID") >= 0);
        t.check(find(review, "Linked to hidden passive") >= 0);
        t.check(find(review, "passive_skill_generic_attribute_strength.txt") < 0);
        let alt, ignored = s.run(str(cmd, "--alternate|--filter-id|^kalguur_keystone_1$"));
        t.check(find(alt, "= Kalguuran\n") >= 0);
        t.check(find(alt, "|stat1_min") >= 0);
    }
}
