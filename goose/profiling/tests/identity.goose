import profiling from "..";
import game from "../../game";
import fixtures_dat from "../../tests/fixtures_dat";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_translated_key(t: Test&) {
    let fields = game::layout("Item:ref|out", 8);
    var f = Fake {};
    f.fake_init(16);
    for i in 4 { f.fake_row(); f.fake_ref(i, 0, i); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let moved: i32[4] = [2, 0, -1, 1];
    let anchor = profiling::Anchor { moved, 4 };
    var mapping: i32[>..] = [];
    t.is_false(profiling::align(table, table, mapping, "Item").valid);
    let joined = profiling::align(table, table, mapping, "Item", anchor);
    t.truth(joined.valid);
    t.equal(joined.moved, 3);
    t.equal(joined.added, 1);
    t.equal(mapping[0], 2);
    t.equal(mapping[2], -1);
    let invalid = profiling::Anchor { moved[..3], 4 };
    t.is_false(profiling::align(table, table, mapping, "Item", invalid).valid);
    t.equal(mapping.len, 4);
}

fn test_blind_identity_scoring(t: Test&) {
    let known: i32[5] = [2, 3, 0, -1, 1];
    let guess: i32[5] = [2, 0, -1, 3, 1];
    let result = profiling::agreement(known, guess);
    t.equal(result.retained, 4);
    t.equal(result.predicted, 4);
    t.equal(result.correct, 2);
    t.equal(result.moved, 4);
    t.equal(result.recovered, 2);
    t.is_false(profiling::usable(3, 5));
    t.truth(profiling::usable(4, 5));
    t.is_false(profiling::usable(1, 1));
}

fn test_empirical_key(t: Test&) {
    let fields = game::layout("Code:ref|string", 8);
    var f = Fake {};
    f.fake_init(8);
    for text, i in ["Metadata/Items/A", "B", "C"] {
        f.fake_row(); f.fake_text(i, 0, text);
    }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    var mapping: i32[>..] = [];
    t.truth(profiling::align(table, table, mapping, "Code").valid);
    t.equal(mapping.len, 3);
    t.is_false(profiling::metadata_paths(table, fields[0]));
}

fn test_unbound_excluded_from_training(t: Test&) {
    let examples = [profiling::Example { 0, 0, -1, false, 1, 4, 3, 0 },
                    profiling::Example { 1, 1, 2, false, 0, 3, 3, 0 }];
    let prior = profiling::train(3, examples, 2);
    t.equal(prior[2].incoming, 1);
    t.equal(prior[0].incoming, 0);
    t.is_false(prior[0].reciprocal);
}

fn test_composite_alignment(t: Test&) {
    let fields = game::layout("Effect:ref|out Level:int", 8);
    var f = Fake {}; f.fake_init(20);
    for i in 4 { f.fake_row(); f.fake_ref(i, 0, i / 2); f.fake_int(i, 16, 1 + i % 2); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let swapped: i32[2] = [1, 0];
    let anchor = profiling::Anchor { swapped, 2 };
    var map: i32[>..] = [];
    t.truth(profiling::pair_join(table, table, fields[0], fields[1], anchor, null, map));
    t.equal(map.len, 4); t.equal(map[0], 2); t.equal(map[3], 1);
    let short = profiling::Anchor { swapped[..1], 2 };
    t.is_false(profiling::pair_join(table, table, fields[0], fields[1], short, null, map));
    t.equal(map.len, 4);
    var dup = Fake {}; dup.fake_init(20);
    for i in 4 { dup.fake_row(); dup.fake_ref(i, 0, i / 2); dup.fake_int(i, 16, 1); }
    dup.fake_finish();
    let bad = game::open_dat(dup.data, fields, 8);
    t.is_false(profiling::pair_join(bad, table, fields[0], fields[1], anchor, null, map));
    t.is_false(profiling::pair_join(table, bad, fields[0], fields[1], anchor, null, map));
    t.equal(map.len, 4);
}

fn test_requirement_owners(t: Test&) {
    let fields = game::layout("BaseItemType:ref|out ReqStr:int ReqDex:int ReqInt:int", 8);
    var f = Fake {}; f.fake_init(28);
    for i in 3 { f.fake_row(); f.fake_ref(i, 0, i); f.fake_int(i, 16, 10 + i); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let rows: i32[4] = [0, 3, 1, 2];
    let base = profiling::Anchor { rows, 4 };
    var owners: i32[>..] = [];
    t.truth(profiling::component_owners("AttributeRequirements.dat", table, table, base, owners));
    t.equal(owners.len, 3);
    t.equal(owners[0], 3); // removed requirements, retained item
    t.equal(owners[1], 1); // different strength
    t.equal(owners[2], 2); // new requirements
    let short = profiling::Anchor { rows[..2], 4 };
    t.is_false(profiling::component_owners("AttributeRequirements.dat", table, table, short, owners));
    t.equal(owners.len, 3);
}

fn test_weapon_owner(t: Test&) {
    let fields = game::layout("BaseItemType:ref|out DamageMin:int DamageMax:int RangeMax:int Speed:int CritChance:int ReloadTime:int", 8);
    var f = Fake {}; f.fake_init(40);
    for i in 2 { f.fake_row(); f.fake_ref(i, 0, i); f.fake_int(i, 16, 10 + i); }
    f.fake_finish();
    let table = game::open_dat(f.data, fields, 8);
    let rows: i32[2] = [1, 0];
    let base = profiling::Anchor { rows, 2 };
    var owners: i32[>..] = [];
    t.is_false(profiling::component_owners("ShieldTypes.dat", table, table, base, owners));
    var edits: profiling::ComponentEdit[>..] = [];
    t.truth(profiling::component_owners("WeaponTypes.dat", table, table, base, owners, edits));
    t.equal(edits.len, 2); t.equal(edits[0].before, 0); t.equal(edits[0].after, 1);
    t.equal(edits[0].field, 0); t.equal(edits[0].owner, 1);
    t.equal(owners.len, 2);
    t.equal(owners[0], 1); t.equal(owners[1], 0);
}
