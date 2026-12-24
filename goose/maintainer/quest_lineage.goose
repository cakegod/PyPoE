namespace maintainer;
import game from "../game";
import source from "../source";
import std;
import dictionary;
import json;

const quest_tables = ["Quest", "QuestRewardOffers", "QuestRewardType", "QuestRewards", "QuestStates", "QuestStaticRewards", "NPCTalk", "BaseItemTypes", "Characters", "Rarity", "QuestFlags", "WorldAreas", "Stats", "NPCs"];
const quest_kinds = ["Quest", "QuestRewardOffer", "QuestRewardType", "QuestReward", "QuestState", "QuestStaticReward", "NPCTalk", "Item", "Character", "Rarity", "QuestFlag", "Area", "Stat", "NPC"];
const q_quest = 0; const q_offer = 1; const q_type = 2; const q_reward = 3; const q_state = 4; const q_static = 5; const q_talk = 6; const q_item = 7; const q_character = 8; const q_rarity = 9; const q_flag = 10; const q_area = 11; const q_stat = 12; const q_npc = 13;
struct QuestRewardRows { first: i32, last: i32, count: i64 }
root struct QuestReviewIndex {
    arena:    u8[>..]                          = [], quest_ids: dictionary<const u8[:], i32> = dictionary<const u8[:], i32> {},
    item_ids: dictionary<const u8[:], i32>     = dictionary<const u8[:], i32> {}, quest_numbers: dictionary<i64, i32> = dictionary<i64, i32> {},
    rewards:  dictionary<i64, QuestRewardRows> = dictionary<i64, QuestRewardRows> {}, next: i32[>..] = [], ready: bool = false,
}
fn quest_row(table: i64, row: i64) -> u8[>..] { return raw_lineage_row(quest_kinds, table, row); }
fn quest_pair(a: i64, b: i64) -> i64 { return a * 1000000 + b; }
fn quest_add_id(arena: u8[>..]&, ids: dictionary<const u8[:], i32>&, value: u8[:], row: i64) {
    if value.len == 0 { return; } let hit = ids.get(value);
    if hit { hit = -2; } else { let at = arena.len; arena.append(value); ids.insert(arena[at..], row as i32); }
}
fn quest_index(ts: game::Table[:], out: u8[>..]&, index: QuestReviewIndex&) -> bool {
    for src in [q_quest, q_item] {
        let t = ts[src]; let id = t.column("Id"); if id.encoding != "ref|string" { return false; }
        for row in t.count {
            let value, state = world_text(t, row, id); if state == WorldTextState.Invalid || value.len > 4096 || !topology_text(value, true) { return false; }
            if src == q_quest { quest_add_id(index.arena, index.quest_ids, value, row); }
            else { quest_add_id(index.arena, index.item_ids, value, row); }
        }
    }
    let quests = ts[q_quest]; let nc = quests.column("QuestId");
    for row in quests.count {
        let field = quests.cells(row, nc); let id = field.integer(0);
        if field.missing(0) || id < 0 { continue; } let prior = index.quest_numbers.get(id);
        if prior { prior = -2; } else { index.quest_numbers.insert(id, row as i32); }
    }
    let rewards = ts[q_reward]; let offers = ts[q_offer]; let reward_offer = rewards.column("RewardOffer"); let reward_item = rewards.column("Reward"); let offer_quest = offers.column("QuestKey");
    for row in rewards.count { index.next.push(-1); }
    for row in rewards.count {
        let o = raw_lineage_ref(rewards, row, reward_offer, offers.count); let item = raw_lineage_ref(rewards, row, reward_item, ts[q_item].count);
        if o < 0 || item < 0 { continue; } let q = raw_lineage_ref(offers, o, offer_quest, quests.count); if q < 0 { continue; }
        let key = quest_pair(q, item); let hit = index.rewards.get(key);
        if hit { index.next[hit.last] = row as i32; hit.last = row as i32; hit.count++; }
        else { index.rewards.insert(key, QuestRewardRows { row as i32, row as i32, 1 }); }
        if !raw_lineage_emit(out, q_reward, str(row, "/RewardOffer,Reward"), quest_row(q_reward, row), "offer quest candidate", quest_row(q_quest, q), str("via=", quest_row(q_offer, o), ";item=", quest_row(q_item, item), ";no grant inference"), "derived_exact_row_join") { return false; }
    }
    index.ready = true; return true;
}
fn quest_lookup(index: QuestReviewIndex&, id: u8[:]) -> i64, const u8[:] {
    let literal = index.quest_ids.get(id); var number = -1; let n, ok = parse_int(id);
    if ok && n >= 0 && str(n) == id { let row = index.quest_numbers.get(n); if row { number = row; } }
    var text = -1; if literal { text = literal; }
    if text == -2 || number == -2 || (text >= 0 && number >= 0 && text != number) { return -2, "ambiguous_explicit_quest_id"; }
    if text >= 0 { return text, if number >= 0 { "literal_id_and_numeric_quest_id" } else { "literal_quest_id" }; }
    if number >= 0 { return number, "numeric_quest_id"; } return -1, "no_exact_quest_id";
}
fn with_quest_lineage<F>(c: WorldLineageCapture, inputs: PassiveTopologyInput[:]) -> bool {
    let refs = [
        WorldReference { q_quest, "NormalReward", q_type, "ref|list|ref|out" }, WorldReference { q_quest, "WorldAreas", q_area, "ref|list|ref|out" },
        WorldReference { q_offer, "QuestKey", q_quest, "ref|out" }, WorldReference { q_offer, "QuestFlag", q_flag, "ref|out" },
        WorldReference { q_type, "Reward", q_item, "ref|out" }, WorldReference { q_type, "QuestFlag", q_flag, "ref|out" },
        WorldReference { q_reward, "RewardOffer", q_offer, "ref|out" }, WorldReference { q_reward, "Characters", q_character, "ref|list|ref|out" }, WorldReference { q_reward, "Reward", q_item, "ref|out" }, WorldReference { q_reward, "RewardRarity", q_rarity, "ref|out" },
        WorldReference { from: q_reward, key: "QuestFlag", to: q_flag, encoding: "ref|out", optional: true, .. },
        WorldReference { q_state, "Quest", q_quest, "ref|out" }, WorldReference { q_state, "FlagsPresent", q_flag, "ref|list|ref|out" }, WorldReference { q_state, "FlagsMissing", q_flag, "ref|list|ref|out" }, WorldReference { q_state, "WorldArea", q_area, "ref|list|ref|out" }, WorldReference { q_state, "QuestItem", q_item, "ref|list|ref|out" },
        WorldReference { q_static, "QuestKey", q_quest, "ref|out" }, WorldReference { q_static, "QuestFlag", q_flag, "ref|out" }, WorldReference { q_static, "RewardStats", q_stat, "ref|list|ref|out" },
        WorldReference { q_talk, "QuestRewardOffersKey", q_offer, "ref|out" }, WorldReference { q_talk, "NPCKey", q_npc, "ref|out" }, WorldReference { q_talk, "QuestFlags1", q_flag, "ref|list|ref|out" }, WorldReference { q_talk, "QuestFlag2", q_flag, "ref|out" }, WorldReference { q_talk, "QuestFlag3", q_flag, "ref|out" },
        WorldReference { from: q_talk, key: "WorldArea1", to: q_area, encoding: "ref|list|ref|out", alt: "ref|out", .. }, WorldReference { q_talk, "WorldArea2", q_area, "ref|out" }, WorldReference { q_talk, "Characters", q_character, "ref|list|ref|out" }];
    let fields = [
        WorldField { q_quest, "Act", "int" }, WorldField { q_quest, "QuestId", "int" }, WorldField { q_reward, "RewardOrder", "int" }, WorldField { q_reward, "RewardLevel", "int" }, WorldField { q_reward, "RewardStack", "int" }, WorldField { q_state, "Order", "int" },
        WorldField { q_quest, "Name", "ref|string" }, WorldField { q_type, "Name", "ref|string" }, WorldField { q_npc, "Name", "ref|string" }, WorldField { q_static, "RewardStatsValues", "ref|list|int" }];
    let ids = [q_quest, q_offer, q_type, q_item, q_character, q_rarity, q_flag, q_area, q_stat, q_npc];
    let pairs = [RawLineagePair { q_static, "RewardStats", "RewardStatsValues", q_stat, "static reward stat slot" }];
    return with_raw_lineage(c, inputs, RawLineageSpec { names: quest_tables, kinds: quest_kinds, references: refs, fields: fields, identities: ids, pairs: pairs, sparse_from: q_item, filter_table: q_talk, filter_key: "QuestRewardOffersKey" }) { sources, rows, tables =>
        var index = QuestReviewIndex {};
        if !quest_index(tables, rows, index) { false } else { F(sources, rows[..], index); true }
    };
}
