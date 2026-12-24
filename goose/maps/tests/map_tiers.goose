import tiers from "..";
import game from "../../game";
import fixtures_dat from "../../tests/fixtures_dat";
import dictionary;
import std;
import testing from "../../../tools/vendor/goose-test/testing";

fn test_series_tiers_use_metadata_columns_and_carry_only_off_atlas(t: Test&) {
    let fields = game::layout("MapsKey:ref|self EarlierTier:int Unrelated:int SelectedTier:int LaterTier:int", 8);
    var raw = Fake {}; raw.fake_init(24);
    for value in [0, 12] {
        raw.fake_row(); let row = raw.count - 1;
        raw.fake_ref(row, 0, if row == 0 { 42 } else { 77 });
        raw.fake_int(row, 8, 16); raw.fake_int(row, 12, 99);
        raw.fake_int(row, 16, value); raw.fake_int(row, 20, 42);
    }
    raw.fake_finish();
    let table = game::open_dat(raw.data, fields, 8);
    let col = table.column(map_column("Selected"));
    let sanctuary = "Metadata/Items/Maps/MapWorldsSanctuary";
    let beach = "Metadata/Items/Maps/MapWorldsBeach";
    var rows = dictionary<i64, i64> {};
    index_map_tiers(table, rows);
    t.equal(map_series_tier(table, rows, 42, col, ""), 0);
    t.equal(map_series_tier(table, rows, 42, col, sanctuary), 16);
    t.equal(map_series_tier(table, rows, 42, col, beach), 0);
    t.equal(map_series_tier(table, rows, 77, col, beach), 12);
    t.equal(map_series_tier(table, rows, 78, col, sanctuary), 0);
}
