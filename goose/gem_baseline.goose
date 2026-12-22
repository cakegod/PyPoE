import std;
import os;
import json;
import dictionary;

// Keep the parsed baseline alive for comparisons. An entry is addressed only
// by the base metadata and variant IDs, never its position or translated name.
struct PreviousGem { row: json::Node&, matched: bool = false }
root struct GemBaseline {
    text:    u8[>..]                      = [],
    decoded: u8[>..]                      = [],
    nodes:   json::Node[>..]              = [],
    keys:    u8[>..]                      = [],
    index:   dictionary<const u8[:], i64> = dictionary<const u8[:], i64> {},
    records: PreviousGem[>..]             = [],
    build:   const u8[:]                  = "",
    digest:  const u8[:]                  = "",
}

fn json_array(node: json::Node?) -> bool {
    guard node else { return false; }
    return match node.val { Arr => true, _ => false };
}

fn required_member(row: json::Node&, key: u8[:]) -> json::Node& {
    let member = json::member(row, key);
    guard member else {
        fail(str("Invalid gem audit baseline: Object missing required field `", key, "`"));
        return row;
    }
    return member;
}

fn baseline_id(value: u8[:]) -> bool {
    if value.len == 0 { return false; }
    each_utf8(value) { cp =>
        if cp >= 128 {
            var points: i32[64] = [0; 64];
            if fold_point(cp as i32, 2, points) <= 0 { return false; }
        } else if !(digit(cp as u8) || (cp >= 'a' && cp <= 'z') || (cp >= 'A' && cp <= 'Z') || cp == '_' || cp == '-') {
            return false;
        }
    };
    return true;
}

fn valid_metadata(path: u8[:]) -> bool {
    if !starts_with(path, "Metadata/") || ends_with(path, "/") { return false; }
    for part in split(path["Metadata/".len..], '/') { if !baseline_id(part) { return false; } }
    return path.len > "Metadata/".len;
}

fn baseline_identity(row: json::Node&, fields: json::Node&) {
    let metadata = field(row, "id");
    fn invalid(reason: u8[:]) { fail(str("Invalid gem audit baseline for ", metadata, ": ", reason)); }
    let kind = field(fields, "class_id");
    let skill = skill_gem_class(kind);
    let uncut = uncut_gem_class(kind);
    if !(skill || uncut) || (json::member(fields, "rarity_id") && field(fields, "rarity_id") != "normal") {
        invalid("Generated gem class or rarity mismatch");
    }
    let base = json::member(fields, "base_item_id");
    let id = field(fields, if base { "base_item_id" } else { "metadata_id" });
    if (base && json::member(fields, "metadata_id")) || !valid_metadata(id) {
        invalid("Item identity requires exactly one explicit game metadata ID");
    }
    for key in ["skill_id", "gem_effect_id"] {
        if json::member(fields, key) && !baseline_id(field(fields, key)) { invalid(str("Invalid Item identity field ", key)); }
    }
    let effect = field(fields, "skill_id");
    let variant = field(fields, "gem_effect_id");
    if skill && (effect.len == 0 || variant.len == 0) { invalid("A skill gem requires both skill_id and gem_effect_id"); }
    var progression = false;
    json::each(fields) { entry =>
        let value, ok = json::as_string(entry);
        if !ok { fail("Invalid gem audit baseline: Expected string fields"); }
        let key = entry.key;
        if gem_table_field(key) || key == "gem_level_count" || key == "gem_min_level" || key == "gem_fixed_level" || starts_with(key, "static_") || starts_with(key, "quality_type")
            || starts_with(key, "level") && key.len > 5 && digit(key[5]) { progression = true; }
    };
    if uncut && (effect.len > 0 || variant.len > 0 || progression) { invalid("An uncut gem cannot have a skill, variant or progression"); }
    var scratch: u8[>..] = [];
    if metadata != id || field(row, "effect") != effect || field(row, "variant") != variant
        || field(row, "game_class") != kind || normalized_gem_value(scratch, "name", field(row, "name")) != field(fields, "name") {
        fail(str("Gem audit baseline identity differs from exported fields for ", metadata));
    }
}

fn validate_previous(row: json::Node&) {
    let incomplete = "Baseline must be a complete gem audit without errors";
    for key in ["id", "name", "effect", "variant", "game_class"] {
        let v .= required_member(row, key);
        let text, ok = json::as_string(v);
        let nullable = key == "effect" || key == "variant";
        if !ok && !(nullable && (match v.val { Null => true, _ => false })) { fail(str("Invalid gem audit baseline: Expected string for ", key)); }
        if ok && nullable && text.len == 0 { fail(str("Gem audit baseline identity differs from exported fields for ", field(row, "id"))); }
    }
    let fields = json::member(row, "fields");
    let findings .= required_member(row, "findings");
    guard fields else { fail(incomplete); return; }
    if !json_object(fields) || !fields.first || trim(field(row, "name")).len == 0 || !json_array(findings) { fail(incomplete); }
    json::each(findings) { note =>
        if field(note, "severity") != "review" || field(note, "check").len == 0 { fail(incomplete); }
    };
    let stats = json::member(row, "untranslated_stats");
    if stats {
        if !json_array(stats) { fail(incomplete); }
        json::each(stats) { entry =>
            let text, ok = json::as_string(entry);
            if !ok { fail(incomplete); }
        };
    }
    let reason = json::member(row, "internal_reason");
    if reason {
        let value, ok = json::as_string(reason);
        if !ok { fail(incomplete); }
    }
    let status = if field(row, "internal_reason").len > 0 { "internal" } else if findings.first { "review" } else { "checked" };
    if field(row, "status") != status { fail(str("Gem audit baseline status contradicts findings for ", field(row, "id"))); }
    baseline_identity(row, fields);
}

fn load_previous(old: GemBaseline&, path: u8[:], language: u8[:]) {
    if !read_file(path, old.text) { fail(str("No such file or directory: ", path)); }
    let report, err = json::parse(old.text, old.nodes, old.decoded);
    guard report else { fail(str("Invalid gem audit baseline: ", err)); return; }
    let version, valid = json::as_i64(required_member(report, "audit_version"));
    let records .= required_member(report, "records");
    let counts .= required_member(report, "counts");
    old.build = field(report, "build");
    old.digest = field(report, "bundle_index_sha256");
    if !build_number(old.build) || !json_array(records) || !json_object(counts) { fail("Invalid gem audit baseline: Expected a complete audit"); }
    if !valid || version != 2 { fail("Incompatible gem audit baseline; regenerate it with this exporter"); }
    if json::member(report, "selected_metadata_ids") { fail("A targeted gem export cannot be a baseline. Use a full gem audit."); }
    if field(report, "language") != language { fail(str("Gem audit baseline must use the same language (", language, ")")); }
    if !records.first || old.digest.len != 64 || !(all(old.digest) { contains("0123456789abcdef", it) }) { fail("Incomplete gem audit baseline"); }
    var totals: GemCount[>..] = [];
    json::each(records) { row =>
        let metadata = field(row, "id");
        let variant = field(row, "variant");
        let key = retain(old.keys, str(metadata, "\x00", variant));
        if old.index.contains(key) {
            fail(str("Duplicate gem audit identity: (", gem_repr(metadata), ", ", if variant.len > 0 { gem_repr(variant) } else { str("None") }, ")"));
        }
        validate_previous(row);
        increase(totals, field(row, "status"));
        old.index.insert(key, old.records.len);
        old.records.push(PreviousGem { row });
    };
    let wrong = "Gem audit baseline counts do not match its records; use the complete, unfiltered report";
    json::each(counts) { amount =>
        if !(any(["checked", "review", "error", "internal"]) { it == amount.key }) { fail(wrong); }
        let n, ok = json::as_i64(amount);
        if !ok || (n != 0 && !(any(totals) { it.key == amount.key && it.count == n })) { fail(wrong); }
    };
    for tally in totals {
        let n, ok = json::as_i64(json::member(counts, tally.key));
        if !ok || n != tally.count { fail(wrong); }
    }
}
