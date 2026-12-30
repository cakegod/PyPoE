import knowledge from "../knowledge";
import profiling from "../profiling";
import os;
import game from "../game";
import formats from "../formats";
import storage from "../storage";
import release from "../release";
import source from "../source";
import gems from "../gems";
import main from "..";
import std;
import testing;
import process;

fn widowhail_export(t: Test&) {
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.check(false, "PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    let exe = str(repo, "/.cache/goose/pypoe");
    let prefix = ["--offline", "unique", "export", "Widowhail"];
    var argv: (const u8[:])[>..] = [exe[..]];
    argv.append(prefix);
    let _, text, _ = t.command(argv[..], ProcessOptions { cwd: repo, limit: 262144 });
    let draft = starts_with(text, "{{Item\n|name = Widowhail\n") && ends_with(text, "}}\n");
    if !draft { t.check(false, "expected one Widowhail item draft"); }
    t.check(draft);
    for field in ["|base_item = Crude Bow\n", "|rarity_id = unique\n", "|explicit1_text = (150-250)% increased bonuses gained from Equipped Quiver\n"] {
        t.check(find(text, field) >= 0);
    }
}

fn unique_batch(t: Test&) {
    let dir = t.temp_dir("", Scratch.Fresh);
    let path = str(dir, "/snapshot.json");
    t.check(write_file(path, "{\"aliases\":{\"Other\":\"A_B-C\"},\"uniques\":[{\"name\":\"A_B-C\",\"base_item\":\"Bow\",\"class_id\":\"Bow\",\"review_note\":\" verify \"},{\"name\":\"Next\",\"base_item\":\"Ring\",\"class_id\":\"Ring\"}]}"));
    var job = BatchPages { directory: dir, offset: 2 };
    batch_uniques(job, path);
    t.equal(job.pages, 2); t.equal(job.held, 1);
    t.equal(job.skipped, 0); t.equal(job.local, 0);
    t.check(find(job.manifest, "\"title\": \"A_B-C\", \"file\": \"00003_A_B-C.wiki\"") >= 0);
    t.check(find(job.manifest, "\"review\": \"verify\"") >= 0);
    var body = str(""); t.check(read_file(str(dir, "/00003_A_B-C.wiki"), body));
    t.equal(body[..], "{{Item\n|name = A_B-C\n|class_id = Bow\n|rarity_id = unique\n|base_item = Bow\n}}");
    t.check(file_exists(str(dir, "/00004_Next.wiki")));
}
