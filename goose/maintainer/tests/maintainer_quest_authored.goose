import maintainer from "..";
import source from "../../source";
import profiling from "../../profiling";
import game from "../../game";
import formats from "../../formats";
import storage from "../../storage";
import gems from "../../gems";
import std;
import testing from "../../../tools/vendor/goose-test/testing";
fn test_authored_quest(t: Test&) {
    var index = maintainer::QuestReviewIndex {}; index.ready = true;
    maintainer::quest_add_id(index.arena, index.item_ids, "Metadata/Items/Test", 0);
    maintainer::quest_add_id(index.arena, index.quest_ids, "QuestA", 0);
    index.rewards.insert(0, maintainer::QuestRewardRows { 0, 0, 1 }); index.next.push(-1);
    let wiki = "{{Item\n|metadata_id=Metadata/Items/Test\n|class_id=Ring\n|rarity_id=normal\n|quest_reward1_type=quest\n|quest_reward1_quest=Quest display\n|quest_reward1_quest_id=QuestA\n|quest_reward1_act=1\n}}";
    var out = str(maintainer::quest_authored_header);
    t.truth(maintainer::quest_authored_page(index, "Test", 0, 1, 1, 1, "wikitext", wiki, out));
    t.truth(find(out, "review_single_raw_row_chain_no_grant_inference") >= 0);
    t.truth(find(out, "literal_quest_id\t0\t1\t") >= 0);
    t.truth(find(out, source::sha256_hex(wiki)) >= 0);
    var stale = str(""); t.truth(maintainer::quest_authored_page(index, "Test", 0, 1, 2, 1, "wikitext", wiki, stale));
    t.truth(find(stale, "held_page_revision_not_confirmed_latest") >= 0);
    t.truth(find(stale, "review_single_raw_row_chain") < 0);
}
