import formats from "../../formats";
import maintainer from "..";
import game from "../../game";
import gems from "../../gems";
import storage from "../../storage";
import source from "../../source";
import profiling from "../../profiling";
import std;
import json;
import testing;

fn tr_capture(text: u8[:]) -> u8[>..] {
    var s = str("{\"query\":{\"pages\":[{\"title\":\"Recipes\",\"ns\":0,\"pageid\":1,\"revisions\":[{\"revid\":17,\"slots\":{\"main\":{\"contentmodel\":\"wikitext\",\"content\":"); json::format_string(s, text); s.append("}}}]}]}}"); return s;
}
fn tr_request(capture: u8[:], kind: u8[:], identity: u8[:], rules: u8[:] = "[]", candidate: u8[:] = "", number: i64 = 1) -> u8[>..] {
    var s = str("{\"page\":\"Recipes\",\"revision\":17,\"source_sha256\":\"", source::sha256_hex(capture), "\",\"table\":", number, ",\"key_kind\":"); json::format_string(s, kind); s.append(",\"identity_column\":"); json::format_string(s, identity); s.append(",\"rules\":"); s.append(rules);
    if candidate.len > 0 { s.append(",\"candidate\":{\"text\":"); json::format_string(s, candidate); s.append(",\"table\":1}"); } s.push('}'); return s;
}
const recipe_table = "{| class=\"wikitable\"\n! ID !! Ingredient !! Amount\n|-\n| A || [[Herb|Leaf]] || 5\n|-\n| B || Stone || 2\n|-\n| C || <nowiki>A||B</nowiki> || {{n/a}}\n|}";
const recipe_candidate = "{| class=\"wikitable\"\n! ID !! Ingredient !! Amount\n|-\n| B || Ore || 2\n|-\n| A || [[Different herb|Leaf]] || 5\n|-\n| C || <nowiki>A||B</nowiki> || {{n/a}}\n|-\n| D || Salt || 7\n|}";
const offer_rules = "[{\"template\":\"Template:Offer row\",\"identity_arg\":\"offer\",\"selector_arg\":\"format\",\"selector_value\":\"row\",\"outputs\":[{\"column\":\"Item\",\"mode\":\"lookup\",\"field\":\"Offers:product\"},{\"column\":\"Price\",\"mode\":\"argument\",\"field\":\"price\"}]},{\"template\":\"Template:Shared offer\",\"identity_arg\":\"id\",\"outputs\":[{\"column\":\"Item\",\"mode\":\"lookup\",\"field\":\"Offers:product\"},{\"column\":\"Price\",\"mode\":\"argument\",\"field\":\"cost\"},{\"column\":\"Notes\",\"mode\":\"argument\",\"field\":\"note\"}]}]";
const offer_table = "{| class=\"vendor\"\n! Item !! Price !! Notes\n|-\n{{Offer row|offer=AB7|format=row|price=5 [[Gold|coins]]}} || {{Tooltip|a=x||y}}\n|-\n{{Offer row|offer=BC8|format=row|price=3}} || Available\n|}";
const offer_candidate = "{| class=\"vendor\"\n! Item !! Price !! Notes\n|-\n{{Shared offer|id=AB7|cost=5 [[Gold|coins]]|note={{Tooltip|a=x||y}}}}\n|-\n{{Shared offer|id=BC8|cost=3|note=Available}}\n|}";
