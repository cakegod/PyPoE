namespace maintainer;
import source from "../source";
import std;
import json;

// Review exact authored numbered fields against raw item/quest row chains.
// Never turn one matching row into a proven grant or vendor inventory.
const quest_authored_header = "page\tpageid\trevision\tcontent_sha256\tordinal\tfield\tline\tstart\tend\tvalue_json\tquest_id_basis\treward_rows\tcandidate_count\tstatus\n";
const quest_authored_fields = ["type", "quest", "quest_id", "act", "class_ids", "npc", "sockets", "item_level", "rarity_id", "notes"];
fn quest_authored_key(key: u8[:]) -> i64, const u8[:] {
    if !starts_with(key, "quest_reward") { return 0, ""; }
    let n, field, sep = split_once(key[12..], '_');
    if !sep || n.len == 0 || n.len > 3 || n[0] == '0' || !contains(quest_authored_fields, field) { return -1, ""; }
    for c in n { if !ascii::is_digit(c) { return -1, ""; } }
    let ordinal, ok = parse_int(n); if !ok || ordinal < 1 || ordinal > 256 { return -1, ""; } return ordinal, field;
}
fn quest_authored_page(index: QuestReviewIndex&, title: u8[:], ns: i64, pageid: i64, latest: i64, revision: i64, model: u8[:], content: u8[:], out: u8[>..]&) -> bool {
    if !index.ready || !corpus_identity(title, ns, pageid, revision) || !corpus_model_valid(model) || latest < 0 || (latest > 0 && latest < revision) || content.len > corpus_max_page || !source::valid_utf8(content) { return false; }
    if ns != 0 || model != "wikitext" || find(content, "quest_reward") < 0 { return true; }
    var args = FieldArgs {}; let digest = source::sha256_hex(content);
    fn append_field(ordinal: i64, key: u8[:], field: FieldValue, basis: u8[:], rows: u8[:], count: i64, status: u8[:]) -> bool {
        var line = str(title, "\t", pageid, "\t", revision, "\t", digest, "\t", ordinal, "\t", key, "\t", field.range.line, "\t", field.range.start, "\t", field.range.end, "\t");
        if field.present { json::format_string(line, field.value); } else { line.append("null"); }
        format(line, "\t", basis, "\t", rows, "\t", count, "\t", status, "\n");
        if out.len > topology_limit - line.len { return false; } out.append(line); return true;
    }
    if !field_args(content, "item", args) { return append_field(0, "", FieldValue { "" }, "", "", 0, "held_unproven_item_field_ranges"); }
    let metadata = field_value(args, content, "metadata_id"); let item = index.item_ids.get(metadata.value);
    let ordinary = metadata.present && field_value(args, content, "rarity_id").value == "normal" && field_entity_key("item", metadata.value) && field_identity("item", metadata.value, content);
    var groups = default<bool[257]>(); var max_group = 0; var malformed = false;
    for key in args.names { let ordinal, field = quest_authored_key(key); if ordinal < 0 { malformed = true; } else if ordinal > 0 { groups[ordinal] = true; max_group = max(max_group, ordinal); } }
    if malformed && !append_field(0, "", FieldValue { "" }, "", "", 0, "held_unrecognized_numbered_reward_fields") { return false; }
    var stopped = malformed; let ready = ordinary && latest == revision;
    for ordinal in 1..max_group + 1 {
        if !groups[ordinal] { stopped = true; continue; }
        let prefix = str("quest_reward", ordinal, "_");
        let kind = field_value(args, content, str(prefix, "type")); let quest = field_value(args, content, str(prefix, "quest"));
        let id = field_value(args, content, str(prefix, "quest_id")); let act = field_value(args, content, str(prefix, "act")); let npc = field_value(args, content, str(prefix, "npc"));
        let shape = kind.value.len > 0 && quest.value.len > 0 && id.value.len > 0 && act.value.len > 0 && (kind.value == "quest" || (kind.value == "vendor" && npc.value.len > 0));
        var state: const u8[:] = "held_unproven_identity"; var basis: const u8[:] = ""; var rows = str(""); var count = 0;
        if !shape || stopped { state = "held_incomplete_or_noncontiguous_reward_fields"; }
        else if !ready { state = if ordinary { "held_page_revision_not_confirmed_latest" } else { "held_unproven_item_identity" }; }
        else if kind.value == "vendor" { state = "held_vendor_inventory_not_captured"; }
        else if !item || item < 0 { state = "held_missing_or_ambiguous_base_item_id"; }
        else if !game_id_token(id.value) { state = "held_nonliteral_quest_id"; }
        else {
            let q, b = quest_lookup(index, id.value); basis = b;
            if q < 0 { state = "held_missing_or_ambiguous_quest_id"; }
            else { let found = index.rewards.get(quest_pair(q, item)); if !found { state = "no_captured_concrete_reward_row"; }
                else { count = found.count; var at = found.first;
                    for i in min(count, 16) { if i > 0 { rows.append(","); } format(rows, at); at = index.next[at]; }
                    if count > 16 { format(rows, ",+", count - 16); }
                    state = if count == 1 { "review_single_raw_row_chain_no_grant_inference" } else { "held_multiple_raw_row_chains" };
                }
            }
        }
        if !shape { stopped = true; }
        for key in quest_authored_fields { let name = str(prefix, key); let field = field_value(args, content, name); if field.present && !append_field(ordinal, name, field, basis, rows, count, state) { return false; } }
    }
    return true;
}
