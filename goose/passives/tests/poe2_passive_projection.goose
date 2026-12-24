import knowledge from "../../knowledge";
import profiling from "../../profiling";
import std;
import os;
import main from "../..";
import formats from "../../formats";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import release from "../../release";
import source from "../../source";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_pinned_passive_graph_and_timeless_drafts(t: Test&) { pinned(t); }
fn pinned<T>(t: T&) {
    var root = str("");
    if !env("PYPOE_TEST_POE2_10122", root) || root.len == 0 { t.skip("requires offline PoE 2 build 1.0.1.2.2"); return; }
    var empty: const u8[:][>..] = [];
    let r = WikiRequest { "passive", 2, empty[..], empty[..], empty[..], empty[..], "", false };
    for alt in [false, true] {
        let rows = RowOptions { alternate: alt }; var out = Drafts { [], [] };
        var job = BatchPages { directory: "", offset: 0, game: 2 };
        passive_export(root, "1.0.1.2.2", "English", r, rows, false, out, true, job);
        t.equal(job.pages, if alt { 76 } else { 9506 }); t.equal(job.held, if alt { 0 } else { 3156 });
        t.equal(job.skipped, if alt { 0 } else { 180 }); t.equal(job.local, 0);
        let hash = if alt { "56dc9d21f096ad331a60b2f99214c1a2b51aa6d58ab8349d57be35451a1dde32" } else { "761d61d295eefdf3429e9e190afe5b8d98af0c970fb4f314304f9e46f26a26cf" };
        t.equal(source::sha256_hex(job.stream)[..], hash);
    }
    let ids = ["kalguur_keystone_1"];
    let one = WikiRequest { "passive", 2, empty[..], ids[..], empty[..], empty[..], "", false };
    let rows = RowOptions { alternate: true }; var out = Drafts { [], [] };
    passive_export(root, "1.0.1.2.2", "English", one, rows, false, out);
    t.equal(out.pages.len, 1);
    t.equal(source::sha256_hex(out.pages[0].body)[..], "5a8c05002d2549c35adfd7e90ed78c523bb43112221131d055249fccbfc1f90c");
}
