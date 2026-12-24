import std;
import game from "../game";

struct ModPrice { name: const u8[:], amount: const u8[:] }
struct PriceSpan { start: i64 = -1, stop: i64 = -1 }
root struct ModPrices {
    bytes: u8[>..] = [], items: ModPrice[>..] = [], spans: PriceSpan[>..] = [],
}

// An unselected price must not force a currency lookup or make a partial export fail.
fn resolve(p: ModPrices&, prices: game::Table&, base: game::Table&, currency: game::RowIndex&, row: i64) -> PriceSpan, u8[>..] {
    if row < 0 || row >= p.spans.len { return PriceSpan { 0, 0 }, str(""); }
    if p.spans[row].start >= 0 { return p.spans[row], str(""); }
    let start = p.items.len;
    let id, present = prices.text(row, prices.column("Id"));
    if present {
        for line in split(embed_file("mod_prices.tsv"), '\n') {
            let code, rules, found = split_once(line, '\t');
            if !found || code != id { continue; }
            if currency.count() == 0 && !currency.build(base, base.column("Id")) {
                return PriceSpan {}, str("Invalid currency index.");
            }
            let entries = split(rules, '\t');
            var resolved: i64[>..] = [];
            for rule in entries {
                let key, _, _ = split_once(rule, ' ');
                let n = currency.lookup(key);
                if n < 0 { return PriceSpan {}, str("Missing currency item '", key, "'"); }
                resolved.push(n);
            }
            for rule, i in entries {
                let _, amount, _ = split_once(rule, ' ');
                let name, _ = base.text(resolved[i], base.column("Name"));
                let at = p.bytes.len; p.bytes.append(name);
                p.items.push(ModPrice { p.bytes[at..], amount });
            }
            break;
        }
    }
    p.spans[row] = PriceSpan { start, p.items.len };
    return p.spans[row], str("");
}
