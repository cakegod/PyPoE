import std;
import game from "../../game";
import prices from "..";
import fixtures_dat from "../../tests/fixtures_dat";
import testing from "../../../tools/vendor/goose-test/testing";

fn test_only_selected_known_prices_resolve_currency(t: Test&) {
    let ids = game::layout("Id:ref|string", 8);
    let items = game::layout("Id:ref|string Name:ref|string", 8);
    var raw = Fake {}; raw.fake_init(8);
    for key, i in ["NoPrice", "Medium", "Special"] { raw.fake_row(); raw.fake_text(i, 0, key); }
    raw.fake_finish();
    var shard = Fake {}; shard.fake_init(16); shard.fake_row();
    shard.fake_text(0, 0, "Metadata/Items/Currency/CurrencyRerollMagicShard");
    shard.fake_text(0, 8, "Fragment localisé"); shard.fake_finish();
    let prices = game::open_dat(raw.data, ids, 8); let base = game::open_dat(shard.data, items, 8);
    var cache = ModPrices {}; cache.spans.resize(prices.count, PriceSpan {}); var currency = game::RowIndex {};
    let unknown, ok = cache.resolve(prices, base, currency, 0);
    t.equal(ok.len, 0); t.equal(unknown.start, unknown.stop); t.equal(currency.count(), 0);
    for i in 2 {
        let span, error = cache.resolve(prices, base, currency, 1);
        t.equal(error.len, 0); t.equal(span.start, 0); t.equal(span.stop, 1);
        t.equal(cache.items[0].name, "Fragment localisé"); t.equal(cache.items[0].amount, "3");
        t.equal(cache.items.len, 1); t.equal(currency.count(), 1);
    }
    let missing, error = cache.resolve(prices, base, currency, 2);
    t.equal(error[..], "Missing currency item 'Metadata/Items/Currency/CurrencyUpgradeToRareShard'");
    t.equal(missing.start, missing.stop); t.equal(cache.items.len, 1);
}
