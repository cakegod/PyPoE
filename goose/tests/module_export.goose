import knowledge from "../knowledge";
import profiling from "../profiling";
import game from "../game";
import storage from "../storage";
import gems from "../gems";
import formats from "../formats";
import release from "../release";
import source from "../source";
import main from "..";
import fixtures_dat from "./fixtures_dat";
import testing from "../../tools/vendor/goose-test/testing";
import std;

fn test_glossary_client_identity_and_editorial_links(t: Test&) {
    var f = Fake {}; f.fake_init(24);
    let ids = ["Hit", "Total", "end"];
    let terms = ["Hit Damage", "Total", ""];
    for key, i in ids {
        f.fake_row(); f.fake_text(i, 0, key); f.fake_text(i, 8, terms[i]); f.fake_text(i, 16, if i == 0 { "a\nline" } else { "" });
    }
    f.fake_finish();
    let schema = game::layout("Id:ref|string Term:ref|string Definition:ref|string", 8);
    let table = game::open_dat(f.data, schema, 8);
    var out = Drafts { [], [] };
    let skipped = keyword_module(table, out);
    t.truth(skipped > 0); t.equal(out.pages.len, 2);
    t.equal(out.pages[0].out, "Module:Keyword/keywords"); t.equal(out.pages[1].out, "Module:Keyword/keywords_lookup");
    t.contains(out.pages[0].body, "default = 'Hit'"); t.contains(out.pages[0].body, "desc = 'a<br>line'");
    t.contains(out.pages[0].body, "no_link = true");
    t.contains(out.pages[1].body, "['end'] = 3");
    t.equal(find(out.pages[1].body, "HitDamage"), -1);
}

fn fake_int_list(f: Fake&, i: i64, pos: i64, items: i64[:], refs: bool) {
    f.fake_ref(i, pos, items.len); f.fake_ref(i, pos + 8, f.payload.len);
    for value in items {
        // DAT external keys have an 8-byte key and a reserved 8-byte value.
        put(f.payload, value); if refs { for j in 12 { f.payload.push(0); } }
    }
}
fn test_pack_preserves_missing_members_and_unpaired_counts(t: Test&) {
    let pcols = game::layout("Id:ref|string MinCount:int MaxCount:int BossCount:int BossMonsterSpawnChance:int WorldAreas:ref|list|ref|out BossMonsters:ref|list|ref|out AdditionalMonsters:ref|list|ref|out AdditionalCounts:ref|list|int", 8);
    let ecols = game::layout("Id:ref|string MonsterPacksKey:ref|out MonsterVarietiesKey:ref|out Weight:int", 8);
    let ids = game::layout("Id:ref|string Name:ref|string", 8);
    var p = Fake {}; p.fake_init(88); p.fake_row(); p.fake_text(0, 0, "wolves");
    let places: i64[] = [0, 1]; let one: i64[] = [0]; let counts: i64[] = [2, 3];
    fake_int_list(p, 0, 24, places, true); fake_int_list(p, 0, 40, one, true);
    fake_int_list(p, 0, 56, one, true); fake_int_list(p, 0, 72, counts, false); p.fake_finish();
    var e = Fake {}; e.fake_init(44);
    for k in 2 { e.fake_row(); e.fake_text(k, 0, if k == 0 { "first" } else { "missing" });
        e.fake_ref(k, 8, 0); e.fake_ref(k, 24, if k == 0 { 0 } else { 0xfefefefe }); e.fake_int(k, 40, 37); }
    e.fake_finish();
    var units = Fake {}; units.fake_init(16); units.fake_row(); units.fake_text(0, 0, "Wolf"); units.fake_text(0, 8, "Wolf"); units.fake_finish();
    var areas = Fake {}; areas.fake_init(16);
    for s, i in ["Forest", "NULL"] { areas.fake_row(); areas.fake_text(i, 0, s); areas.fake_text(i, 8, s); } areas.fake_finish();
    let tables = [game::open_dat(p.data, pcols, 8), game::open_dat(e.data, ecols, 8), game::open_dat(units.data, ids, 8), game::open_dat(areas.data, ids, 8)];
    var out = Drafts { [], [] };
    t.equal(pack_module(tables[..], out), 2); t.equal(out.pages.len, 1);
    let draft = out.pages[0]; t.equal(draft.out, "Module:Monster_packs/data");
    t.contains(draft.body, "position = 2"); t.contains(draft.body, "entry_id = 'missing'"); t.contains(draft.body, "unpaired_additional_counts = {\n\t\t\t2,\n\t\t\t3");
    t.equal(find(draft.body, "'NULL'"), -1); t.equal(find(draft.body, "\t\t\t\tcount ="), -1);
}
