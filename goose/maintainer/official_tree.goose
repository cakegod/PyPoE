namespace maintainer;
import source from "../source";
import profiling from "../profiling";
import std;
import json;
import dictionary;

// Captured public-export observations, separate from installed DAT/PSG and
// authored wiki requirements. No inferred allocation or reachability.
struct OfficialTreeCapture { revision: const u8[:], sha256: const u8[:] }
const official_tree_repository = "https://github.com/grindinggear/poe2-skilltree-export";
const official_tree_header = "source\tkind\trepository\tpath\trevision\tbytes\tsha256\ttree\tprovenance\n";
const official_tree_max = 16 * 1024 * 1024;
const official_tree_output_max = 64 * 1024 * 1024;
fn official_tree_revision(s: u8[:]) -> bool {
    if s.len != 40 || s == "0000000000000000000000000000000000000000" { return false; }
    for ch in s { if !ascii::is_digit(ch) && !(ch >= 'a' && ch <= 'f') { return false; } }
    return true;
}
fn official_tree_id(s: u8[:]) -> i64 {
    if s.len == 0 || s.len > 10 || (s[0] == '0' && s.len > 1) { return -1; }
    var id = 0;
    for ch in s { if !ascii::is_digit(ch) { return -1; } id = id * 10 + ch - '0'; }
    return if id <= 0xffffffff { id } else { -1 };
}
fn official_tree_number(n: json::Node?) -> i64 {
    let id, ok = json::as_i64(n);
    return if ok && id >= 0 && id <= 0xffffffff { id } else { -1 };
}
fn official_tree_node(id: u8[:], is_override: bool = false) -> u8[>..] {
    return str(if is_override { "TreeSkillOverride:" } else { "TreeNode:" }, id);
}

// Internal typed observations are ephemeral until the complete capture has
// validated. Consumers stage privately; the public TSV callback remains atomic.
struct OfficialRow { ordinal: i64, locator: const u8[:], entity: const u8[:], relation: const u8[:], value: const u8[:], detail: const u8[:], certainty: const u8[:], text: const u8[:] }
fn visit_official_tree<Visit>(c: OfficialTreeCapture, raw: u8[:], manifest: u8[>..]&) -> bool {
    if raw.len == 0 || raw.len > official_tree_max || !official_tree_revision(c.revision) ||
       !source::valid_sha256(c.sha256) || !source::valid_utf8(raw) || source::sha256_hex(raw) != c.sha256 { return false; }
    var doc: json::Node[>..] = []; var decoded = str("");
    let root, error = json::parse(raw, doc, decoded);
    if !profiling::snapshot_object(root) { return false; }
    let tree, ok = json::as_string(json::member(root, "tree"));
    let nodes = json::member(root, "nodes"); let overrides = json::member(root, "skillOverrides");
    let classes = json::member(root, "classes");
    if !ok || tree.len > 128 || !topology_text(tree) || !classes || !profiling::snapshot_array(classes) || !nodes || !overrides { return false; }
    let class_count = match classes.val { Arr a => a.count, _ => 0 };
    if class_count == 0 || class_count > 128 { return false; }
    let header = str(official_tree_header, "0\tJSON\t", official_tree_repository, "\tdata.json\t", c.revision, "\t", raw.len, "\t", c.sha256, "\t", tree, "\tdeclared_repository_revision_bytes\n");
    var ids = dictionary<i64, u8> {}; var owners = dictionary<const u8[:], bool> {}; var valid = true;
    for i in 2 {
        let map: json::Node& = if i == 0 { nodes } else { overrides };
        let count = match map.val { Obj o => o.count, _ => -1 };
        if count < 0 || count > 131072 || (i == 0 && count == 0) { return false; }
        let bit = (1 << i) as u8; var root_seen = false;
        json::each(map) { entry =>
            if !profiling::snapshot_object(entry) { return false from visit_official_tree; }
            if i == 0 && entry.key == "root" {
                if root_seen || json::member(entry, "skill") { return false from visit_official_tree; }
                root_seen = true;
            } else {
                let id = official_tree_id(entry.key);
                if id < 0 || official_tree_number(json::member(entry, "skill")) != id { return false from visit_official_tree; }
                let bits = ids.get(id);
                if bits { if (bits & bit) != 0 { return false from visit_official_tree; } bits |= bit; }
                else { ids.insert(id, bit); }
            }
        };
        if i == 0 && !root_seen { return false; }
    }
    json::each(classes) { entry =>
        if !profiling::snapshot_object(entry) { return false from visit_official_tree; }
        let asc = json::member(entry, "ascendancies");
        if !asc || !profiling::snapshot_array(asc) { return false from visit_official_tree; }
        let count = match asc.val { Arr a => a.count, _ => -1 };
        if count > 128 { return false from visit_official_tree; }
        json::each(asc) { a =>
            if !profiling::snapshot_object(a) { return false from visit_official_tree; }
            let id, present = json::as_string(json::member(a, "id"));
            if !present || id.len > 256 || !game_id_token(id) || !owners.insert(id, true) { return false from visit_official_tree; }
        };
    };
    var bytes = topology_rows_header.len; var ordinal = 0;
    fn emit(loc: u8[:], entity: u8[:], relation: u8[:], value: u8[:], detail: u8[:] = "", certainty: u8[:] = "raw", decoded_text: u8[:] = "") {
        if !valid { return; }
        let size = loc.len + entity.len + relation.len + value.len + detail.len + certainty.len + 16;
        // Exact historic output-cap check, even for a filtered consumer.
        if bytes > official_tree_output_max - size { valid = false; return; }
        bytes += size - 8; valid = Visit(OfficialRow { ordinal, loc, entity, relation, value, detail, certainty, decoded_text }); ordinal++;
    }
    fn text(loc: u8[:], entity: u8[:], key: u8[:], n: json::Node?, id: bool = false) {
        if !n { return; }
        match n.val {
            Null => { emit(loc, entity, key, "=null", "null_text", "unresolved"); },
            Str s => {
                if s.s.len > 1048576 || !source::valid_utf8(s.s) || (id && !topology_text(s.s, true)) { valid = false; return; }
                var value = str("="); json::format_string(value, s.s); emit(loc, entity, key, value, "json_string", if id && s.s.len == 0 { "unresolved" } else { "raw" }, s.s);
            },
            _ => { valid = false; },
        }
    }
    // Expect=0 resolves either map but preserves overlap as ambiguous.
    fn refer(loc: u8[:], entity: u8[:], relation: u8[:], id: i64, expect: i64 = 0) {
        let hit = ids.get(id); var bits = 0; if hit { bits = hit; }
        let kind = if expect == 0 { bits } else { bits & expect };
        if kind == 1 || kind == 2 { emit(loc, entity, relation, official_tree_node(str(id), kind == 2), if kind == 2 { "override_map_reference" } else { "node_map_reference" }); }
        else { emit(loc, entity, relation, str("=", id), if kind == 3 { "ambiguous_both_maps" } else if bits != 0 { "wrong_reference_map" } else { "unresolved_numeric_id" }, "unresolved"); }
    }
    fn owner(loc: u8[:], entity: u8[:], relation: u8[:], field: json::Node?) {
        let id, present = json::as_string(field);
        if !present || id.len > 256 || !game_id_token(id) { valid = false; return; }
        if owners.contains(id) { emit(loc, entity, relation, str("TreeAscendancy:", id), "declared_owner_id"); }
        else { emit(loc, entity, relation, str("=", id), "owner_id_not_declared", "unresolved"); }
    }
    fn array_count(field: json::Node?, loc: u8[:], entity: u8[:], key: u8[:]) -> i64 {
        if !field || !profiling::snapshot_array(field) { valid = false; return -1; }
        let count = match field.val { Arr a => a.count, _ => -1 };
        if count > 131072 { valid = false; return -1; }
        if count == 0 { emit(loc, entity, key, "=[]", "empty_array"); }
        return count;
    }
    fn stats(field: json::Node?, loc: u8[:], entity: u8[:], key: u8[:]) {
        if !field { return; }
        if array_count(field, loc, entity, key) < 0 { return; }
        var i = 0;
        json::each(field) { entry =>
            let value, ok = json::as_string(entry); if !ok { valid = false; return; }
            text(str(loc, "/", i), entity, key, entry); i++;
        };
    }
    fn display_atom(out: u8[>..]&, n: json::Node?, is_text: bool) -> bool {
        if !n { return false; }
        match n.val {
            Null => out.append("null"),
            Str s => { if !is_text || s.s.len > 1048576 || !source::valid_utf8(s.s) { return false; } json::format_string(out, s.s); },
            Int v => { if is_text { return false; } json::format_int(out, v.v); },
            _ => { return false; },
        }
        return out.len <= 1048576;
    }
    fn display_values(out: u8[>..]&, n: json::Node&) -> bool {
        if match n.val { Null => true, _ => false } { out.append("null"); return true; }
        let count = match n.val { Arr a => a.count, _ => -1 };
        if count < 0 || count > 131072 { return false; }
        out.push('['); var i = 0;
        json::each(n) { pair =>
            if !(match pair.val { Arr a => a.count == 2, _ => false }) { return false from display_values; }
            let first = pair.first; if !first { return false from display_values; }
            if i > 0 { out.push(','); } out.push('['); i++;
            if !display_atom(out, first, true) { return false from display_values; }
            out.push(','); if !display_atom(out, first.next, false) { return false from display_values; }
            out.push(']');
        };
        out.push(']'); return out.len <= 1048576;
    }
    fn properties(field: json::Node?, loc: u8[:], entity: u8[:], key: u8[:]) {
        if !field { return; }
        if array_count(field, loc, entity, key) < 0 { return; }
        var i = 0;
        json::each(field) { property =>
            if !profiling::snapshot_object(property) { valid = false; return; }
            var value = str("={"); var j = 0;
            json::each(property) { member =>
                let kind = if member.key == "name" { 0 } else if member.key == "displayMode" || member.key == "type" { 1 } else if member.key == "values" { 2 } else { -1 };
                if kind < 0 { valid = false; return; }
                if j > 0 { value.push(','); } j++; json::format_key(value, member.key);
                let ok = if kind == 2 { display_values(value, member) } else { display_atom(value, member, kind == 0) };
                if !ok { valid = false; return; }
            };
            value.push('}'); if value.len > 1048576 { valid = false; return; }
            emit(str(loc, "/", i), entity, key, value, "json_display_property"); i++;
        };
    }
    // Display text belongs to this exact captured object/ordinal. Never join
    // by a display name or turn repeated coordinates into independent grants.
    fn granted(field: json::Node?, loc: u8[:], entity: u8[:], key: u8[:]) {
        if !field { return; }
        if !profiling::snapshot_object(field) { valid = false; return; }
        emit(loc, entity, key, "=present", "raw_granted_skill_object");
        for name in ["name", "baseType", "typeLine", "descrText", "secDescrText"] { text(str(loc, "/", name), entity, str(key, ".", name), json::member(field, name)); }
        properties(json::member(field, "properties"), str(loc, "/properties"), entity, str(key, ".properties"));
        let tabs = json::member(field, "gemTabs"); if !tabs { return; }
        let at = str(loc, "/gemTabs"); let relation = str(key, ".gemTabs");
        if array_count(tabs, at, entity, relation) < 0 { return; }
        let pages_key = str(relation, ".pages"); let stats_key = str(pages_key, ".stats"); var i = 0;
        json::each(tabs) { tab =>
            if !profiling::snapshot_object(tab) { valid = false; return; }
            let path = str(at, "/", i); i++;
            emit(path, entity, relation, "=present", "raw_tab_object");
            text(str(path, "/name"), entity, str(relation, ".name"), json::member(tab, "name"));
            let pages = json::member(tab, "pages"); if pages {
                let page_path = str(path, "/pages");
                if array_count(pages, page_path, entity, pages_key) < 0 { return; }
                var j = 0; json::each(pages) { page =>
                    if !profiling::snapshot_object(page) { valid = false; return; }
                    let p = str(page_path, "/", j); j++;
                    emit(p, entity, pages_key, "=present", "raw_page_object");
                    for name in ["skillName", "description"] { text(str(p, "/", name), entity, str(pages_key, ".", name), json::member(page, name)); }
                    stats(json::member(page, "stats"), str(p, "/stats"), entity, stats_key);
                    properties(json::member(page, "properties"), str(p, "/properties"), entity, str(pages_key, ".properties"));
                };
            }
        };
    }
    for section in 2 {
        let map: json::Node& = if section == 0 { nodes } else { overrides }; let prefix = if section == 0 { "nodes/" } else { "skillOverrides/" };
        json::each(map) { entry =>
            if !valid { return false from visit_official_tree; }
            let loc = str(prefix, entry.key); let entity = official_tree_node(entry.key, section != 0);
            emit(loc, entity, "map key", str("=", entry.key), if section == 0 { "node_map" } else { "override_map" });
            if entry.key != "root" { emit(str(loc, "/skill"), entity, "skill", str("=", entry.key), "explicit_matching_numeric_id"); }
            for key in ["id", "name"] { text(str(loc, "/", key), entity, key, json::member(entry, key), key == "id"); }
            stats(json::member(entry, "stats"), str(loc, "/stats"), entity, "stats");
            granted(json::member(entry, "grantedSkill"), str(loc, "/grantedSkill"), entity, "grantedSkill");
            let own = json::member(entry, "ascendancyId"); if own { owner(str(loc, "/ascendancyId"), entity, "ascendancyId", own); }
            for flag in ["isNotable", "isFree", "isAscendancyStart", "isMultipleChoice", "isMultipleChoiceOption", "isMultipleChoiceVariant", "hideConnection"] {
                let field = json::member(entry, flag); if !field { continue; }
                let value, yes = json::as_bool(field); if !yes { return false from visit_official_tree; }
                emit(str(loc, "/", flag), entity, flag, if value { "=true" } else { "=false" });
            }
            if section == 0 {
                for key in ["in", "out"] {
                    let field = json::member(entry, key); let at = str(loc, "/", key);
                    if !field || array_count(field, at, entity, key) < 0 { return false from visit_official_tree; }
                    var i = 0; json::each(field) { target =>
                        let value, yes = json::as_string(target); let id = official_tree_id(value);
                        if !yes || (id < 0 && value != "root") { return false from visit_official_tree; }
                        if value == "root" { emit(str(at, "/", i), entity, key, "TreeNode:root", "node_map_reference"); }
                        else { refer(str(at, "/", i), entity, key, id, 1); } i++;
                    };
                }
            }
            let constraint = json::member(entry, "unlockConstraint");
            if constraint {
                let at = str(loc, "/unlockConstraint");
                if !profiling::snapshot_object(constraint) { return false from visit_official_tree; }
                emit(at, entity, "unlockConstraint", "=present", "raw_constraint_object_no_logical_inference");
                json::each(constraint) { field =>
                    if field.key == "nodes" {
                        let path = str(at, "/nodes");
                        if array_count(field, path, entity, "unlockConstraint.nodes") < 0 { return false from visit_official_tree; }
                        var i = 0; json::each(field) { target =>
                            let id = official_tree_number(target); if id < 0 { return false from visit_official_tree; }
                            refer(str(path, "/", i), entity, "unlockConstraint.nodes", id); i++;
                        };
                    } else if field.key == "ascendancy" { owner(str(at, "/ascendancy"), entity, "unlockConstraint.ascendancy", field); }
                    else {
                        if field.key.len > 256 || !topology_text(field.key) { return false from visit_official_tree; }
                        emit(at, entity, "uninterpreted constraint field", str("=", field.key), "meaning_unknown", "unresolved");
                    }
                };
            }
            let parent = json::member(entry, "multipleChoiceParent");
            if parent { let id = official_tree_number(parent); if id < 0 { return false from visit_official_tree; } refer(str(loc, "/multipleChoiceParent"), entity, "multipleChoiceParent", id, 1); }
            let variants = json::member(entry, "variantEffects");
            if variants {
                let at = str(loc, "/variantEffects");
                if array_count(variants, at, entity, "variantEffects") < 0 { return false from visit_official_tree; }
                var i = 0; json::each(variants) { variant =>
                    if !profiling::snapshot_object(variant) { return false from visit_official_tree; }
                    let id = official_tree_number(json::member(variant, "effect")); if id < 0 { return false from visit_official_tree; }
                    refer(str(at, "/", i, "/effect"), entity, "variantEffects.effect", id);
                    stats(json::member(variant, "stats"), str(at, "/", i, "/stats"), entity, "variantEffects.stats");
                    granted(json::member(variant, "grantedSkill"), str(at, "/", i, "/grantedSkill"), entity, "variantEffects.grantedSkill"); i++;
                };
            }
            let starts = json::member(entry, "classStartIndex");
            if starts {
                let at = str(loc, "/classStartIndex");
                if array_count(starts, at, entity, "classStartIndex") < 0 { return false from visit_official_tree; }
                var i = 0; json::each(starts) { start =>
                    let id = official_tree_number(start); if id < 0 { return false from visit_official_tree; }
                    if id < class_count { emit(str(at, "/", i), entity, "classStartIndex", str("TreeClassRow:", id), "declared_class_ordinal"); }
                    else { emit(str(at, "/", i), entity, "classStartIndex", str("=", id), "class_ordinal_out_of_bounds", "unresolved"); } i++;
                };
            }
        };
    }
    fn pairs(loc: u8[:], entity: u8[:], field: json::Node?) {
        if !field { return; }
        match field.val {
            Arr a => { if a.count != 0 { valid = false; } else { emit(loc, entity, "overridePairs", "=[]", "empty_array"); } },
            Obj o => {
                if o.count > 131072 { valid = false; return; }
                if o.count == 0 { emit(loc, entity, "overridePairs", "={}", "empty_object"); }
                var seen = dictionary<i64, bool> {};
                json::each(field) { pair =>
                    let origin = official_tree_id(pair.key); let target = official_tree_number(pair);
                    if origin < 0 || target < 0 || !seen.insert(origin, true) { valid = false; return; }
                    let at = str(loc, "/", pair.key);
                    refer(at, entity, "overridePairs.target", target, 2);
                    refer(at, entity, "overridePairs.source", origin, 1);
                };
            },
            _ => { valid = false; },
        }
    }
    var i = 0; json::each(classes) { entry =>
        if !valid { return false from visit_official_tree; }
        let loc = str("classes/", i); let entity = str("TreeClassRow:", i);
        emit(loc, entity, "class ordinal", str("=", i));
        text(str(loc, "/name"), entity, "name", json::member(entry, "name"));
        pairs(str(loc, "/overridePairs"), entity, json::member(entry, "overridePairs"));
        let asc = json::member(entry, "ascendancies"); if !asc { return false from visit_official_tree; }
        var j = 0; json::each(asc) { a =>
            let path = str(loc, "/ascendancies/", j);
            let id, present = json::as_string(json::member(a, "id")); let target = str("TreeAscendancy:", id);
            emit(str(path, "/id"), entity, "ascendancies", target, "declared_class_ascendancy");
            text(str(path, "/name"), target, "name", json::member(a, "name"));
            pairs(str(path, "/overridePairs"), target, json::member(a, "overridePairs")); j++;
        };
        i++;
    };
    if !valid { return false; } manifest.append(header); return true;
}
fn official_row_tsv(out: u8[>..]&, r: OfficialRow) -> bool {
    return raw_lineage_emit(out, 0, r.locator, r.entity, r.relation, r.value, r.detail, r.certainty);
}
fn with_official_tree<F>(c: OfficialTreeCapture, raw: u8[:]) -> bool {
    var manifest = str(""); var rows = str(topology_rows_header);
    let ok = visit_official_tree(c, raw, manifest) { r => official_row_tsv(rows, r) };
    if !ok { return false; } F(manifest[..], rows[..]); return true;
}
