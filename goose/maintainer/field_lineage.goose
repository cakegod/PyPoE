namespace maintainer;
import std;
import json;
import dictionary;
import source;
import profiling;
import game;
import gems from "../gems";

struct LineageArtifact { table: const u8[:], logical_path: const u8[:], sha256: const u8[:], raw: const u8[:] }
fn lineage_artifact(a: LineageArtifact, language: u8[:]) -> bool {
    if a.table.len == 0 || a.table.len > 128 || a.raw.len == 0 || a.raw.len > 64 * 1024 * 1024 || !source::valid_sha256(a.sha256) || source::sha256_hex(a.raw) != a.sha256 { return false; }
    for suffix in [".datc64", ".dat64", ".dat"] {
        let name = str(a.table, suffix);
        if language == "English" && contains([str("Data/Balance/", name)[..], str("Data/", name)[..]], a.logical_path) { return true; }
        if language != "English" && contains([str("Data/Balance/", language, "/", name)[..], str("Data/", language, "/", name)[..]], a.logical_path) { return true; }
    }
    return false;
}
fn weapon_field_lineage(capture: DraftCapture, drafts: u8[:], language: u8[:], sources: LineageArtifact[:], limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if capture.topic != "item" || sources.len != 2 || capture.build.len > 64 || !source::valid_patch(capture.build) || !source::valid_sha256(capture.sha256) || capture.sha256 != source::sha256_hex(drafts) ||
       drafts.len == 0 || drafts.len > field_max_stream || !source::valid_utf8(drafts) || capture.records <= 0 || capture.records > 1000000 || limit < 1 || limit > 10000 || byte_limit < 256 || byte_limit > context_max_bytes ||
       language.len == 0 || language.len > 64 { return false; }
    for ch in language { if !ascii::is_alpha(ch) && ch != ' ' { return false; } }
    let layout = game::layout_digest_for(2, capture.build); if !source::valid_sha256(layout) { return false; }
    let names = ["BaseItemTypes", "WeaponTypes"]; var table_at: i64[2] = [-1, -1];
    for a, i in sources {
        if !lineage_artifact(a, language) { return false; }
        var index = -1; for name, j in names { if name == a.table { index = j; break; } } if index < 0 || table_at[index] >= 0 { return false; } table_at[index] = i;
    }
    let bc = game::schema(2, capture.build, names[0]); let wc = game::schema(2, capture.build, names[1]);
    let base, be = game::checked_dat(sources[table_at[0]].raw, bc, 8); let weapon, we = game::checked_dat(sources[table_at[1]].raw, wc, 8);
    if be != 0 || we != 0 || base.count > 1000000 || weapon.count > 1000000 { return false; }
    let idcol = base.column("Id"); let ownercol = weapon.column("BaseItemType");
    if idcol.encoding != "ref|string" || ownercol.encoding != "ref|out" { return false; }
    for spec in game::weapon_numeric { if weapon.column(spec.column).encoding != "int" { return false; } }
    var ids = dictionary<const u8[:], i32> {}; var names_arena = str("");
    for i in base.count { let id, ok = base.text(i, idcol); if !ok || !source::valid_utf8(id) || id.len == 0 { return false; } let old = ids.get(id); if old { old = -1; } else { let at = names_arena.len; names_arena.append(id); ids.insert(names_arena[at..], i as i32); } }
    var owners = dictionary<i64, i32> {};
    for r in weapon.count { let cell = weapon.cells(r, ownercol); if cell.missing(0) { return false; } let i = cell.integer(0); if i < 0 || i >= base.count { return false; } let old = owners.get(i); if old { old = -2; } else { owners.insert(i, r as i32); } }
    var header = str("{\"format\":\"maintainer.field_lineage.v1\",\"topic\":\"item\",\"untrusted_data\":true,\"publish_authorized\":false,\"proof_scope\":\"native_weapon_numeric_component_only\",\"class_scope\":\"declared_class_contract_raw_class_unverified\",\"build\":"); json::format_string(header, capture.build); context_field(header, "layout_sha256", layout); context_field(header, "draft_sha256", capture.sha256); context_field(header, "language", language); header.append(",\"sources\":[");
    for name, i in names { if i > 0 { header.push(','); } let a = sources[table_at[i]]; header.append("{\"table\":"); json::format_string(header, name); context_field(header, "logical_path", a.logical_path); context_field(header, "sha256", a.sha256); format(header, ",\"bytes\":", a.raw.len, "}"); } header.append("],\"rows\":[");
    const reserve = 240; if header.len + reserve > byte_limit { return false; }
    var rows = str(""); var seen = dictionary<const u8[:], bool> {}; var storage = str(""); var ordinal = 0; var offset = 0; var fields = 0; var reproduced = 0; var unsupported = 0; var mismatch = 0; var held = 0; var included = 0;
    let parsed = profiling::visit_drafts(drafts, "item") { id, record, f =>
        ordinal++; if ordinal > capture.records || offset + record.len > drafts.len || drafts[offset..offset + record.len] != record { return false from weapon_field_lineage; }
        let at = storage.len; storage.append(id); if !seen.insert(storage[at..], true) { return false from weapon_field_lineage; }
        var args = FieldArgs {}; if !field_args(record, "item", args, true) { return false from weapon_field_lineage; }
        let cls = field_value(args, record, "class_id"); let hit = ids.get(id); let b = if hit { hit } else { -1 }; let found = owners.get(b); let w = if found { found } else { -1 };
        let class_ok = contains(["Bow", "Crossbow", "Claw", "Dagger", "Flail", "One Hand Axe", "One Hand Mace", "One Hand Sword", "Quarterstaff", "Sceptre", "Spear", "Staff", "Talisman", "Two Hand Axe", "Two Hand Mace", "Two Hand Sword", "Wand", "Warstaff"], cls.value);
        let identity = field_identity("item", id, record) && class_ok && b >= 0 && w >= 0;
        let low = game::weapon_numeric_value(weapon, w, 0); let high = game::weapon_numeric_value(weapon, w, 1);
        for name in args.names {
            if contains(["metadata_id", "class_id", "rarity_id", "name"], name) { continue; }
            fields++; let value = field_value(args, record, name); var pick = -1; for spec, i in game::weapon_numeric { if spec.field == name { pick = i; break; } }
            var status: const u8[:] = "unsupported"; var rendered = str(""); var raw_value: i64 = -1;
            if pick < 0 { unsupported++; }
            else if !identity || low < 0 || high < low { status = "held"; held++; }
            else {
                let spec = game::weapon_numeric[pick]; let col = weapon.column(spec.column); let cell = weapon.cells(w, col); let actual = game::weapon_numeric_value(weapon, w, pick);
                if !cell.missing(0) && actual > 0 { raw_value = cell.integer(0); game::append_equipment_number(rendered, actual, spec.scale); }
                if rendered.len == 0 || rendered != value.value { status = "mismatch"; mismatch++; } else { status = "native_source_reproduced"; reproduced++; }
            }
            if included >= limit { continue; }
            var row = str("{\"entity\":"); json::format_string(row, str("Item:", id)); context_field(row, "field", name); context_field(row, "status", status); context_field(row, "draft_value", value.value);
            format(row, ",\"record\":", ordinal, ",\"draft_start_byte\":", offset + value.range.start, ",\"draft_end_byte\":", offset + value.range.end);
            if pick >= 0 && identity && low >= 0 && high >= low {
                let spec = game::weapon_numeric[pick]; let col = weapon.column(spec.column); let start = 4 + w * weapon.width + col.offset;
                context_field(row, "source_table", "WeaponTypes"); context_field(row, "source_column", col.name); context_field(row, "source_sha256", sources[table_at[1]].sha256); context_field(row, "rendered_value", rendered);
                format(row, ",\"base_row\":", b, ",\"owner_row\":", w, ",\"owner_start_byte\":", 4 + w * weapon.width + ownercol.offset, ",\"owner_end_byte\":", 4 + w * weapon.width + ownercol.offset + ownercol.size, ",\"source_start_byte\":", start, ",\"source_end_byte\":", start + col.size, ",\"raw_value\":", raw_value, ",\"scale\":", spec.scale);
                context_field(row, "transform", if pick == 2 { "native_half_up_100000_over_milliseconds" } else { "identity" });
                let id_at = 4 + b * base.width + idcol.offset; let text_at = base.base + game::pointer(base.data, id_at, base.word); var text_end = text_at;
                let decoded_id, ok = game::utf16(base.data, text_end, true); if !ok || decoded_id != id { return false from weapon_field_lineage; }
                format(row, ",\"base_id_pointer_start_byte\":", id_at, ",\"base_id_pointer_end_byte\":", id_at + idcol.size, ",\"base_id_text_start_byte\":", text_at, ",\"base_id_text_end_byte\":", text_end + 2);
            }
            row.push('}'); if header.len + rows.len + row.len + reserve + (if rows.len > 0 { 1 } else { 0 }) > byte_limit { continue; } if rows.len > 0 { rows.push(','); } rows.append(row); included++;
        }
        offset += record.len + 2; true
    };
    if !parsed || ordinal != capture.records { return false; }
    let footer = str("],\"coverage\":{\"records\":", ordinal, ",\"numeric_fields\":", fields, ",\"source_reproduced\":", reproduced, ",\"unsupported\":", unsupported, ",\"mismatch\":", mismatch, ",\"held\":", held, ",\"included_rows\":", included, ",\"omitted_rows\":", fields - included, "}}\n");
    if header.len + rows.len + footer.len > byte_limit { return false; } out.append(header); out.append(rows); out.append(footer); return true;
}

fn field_lineage(capture: DraftCapture, drafts: u8[:], language: u8[:], sources: LineageArtifact[:], limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    return if capture.topic == "gem" { gem_field_lineage(capture, drafts, language, sources, limit, byte_limit, out) }
           else { weapon_field_lineage(capture, drafts, language, sources, limit, byte_limit, out) };
}

fn lineage_ref(t: game::Table&, row: i64, name: u8[:], count: i64) -> i64 {
    let col = t.column(name); let cell = t.cells(row, col); if col.encoding != "ref|out" || cell.missing(0) { return -1; }
    let ref = cell.integer(0); return if ref >= 0 && ref < count { ref } else { -1 };
}
fn lineage_witness(out: u8[>..]&, table: u8[:], t: game::Table&, row: i64, col: game::Column) {
    let at = 4 + row * t.width + col.offset; out.append("{\"table\":"); json::format_string(out, table); context_field(out, "column", col.name); format(out, ",\"row\":", row, ",\"start_byte\":", at, ",\"end_byte\":", at + col.size);
    if col.encoding == "ref|string" {
        let first = t.base + game::pointer(t.data, at, t.word); var end = first; let value, ok = game::utf16(t.data, end, true);
        if ok { format(out, ",\"text_start_byte\":", first, ",\"text_end_byte\":", end + 2); }
    }
    out.push('}');
}
// Deliberately narrow header projection. Variant-list membership and the
// exact granted effect/class are proven; progression, CSD, cost types and
// availability/renderability are NOT inferred from these five tables.
fn gem_field_lineage(capture: DraftCapture, drafts: u8[:], language: u8[:], sources: LineageArtifact[:], limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if capture.topic != "gem" || sources.len != 5 || capture.build.len > 64 || !source::valid_patch(capture.build) || !source::valid_sha256(capture.sha256) ||
       drafts.len == 0 || drafts.len > field_max_stream || !source::valid_utf8(drafts) || capture.sha256 != source::sha256_hex(drafts) || capture.records <= 0 || capture.records > 1000000 ||
       limit < 1 || limit > 10000 || byte_limit < 256 || byte_limit > context_max_bytes || language.len == 0 || language.len > 64 { return false; }
    for ch in language { if !ascii::is_alpha(ch) && ch != ' ' { return false; } }
    let layout = game::layout_digest_for(2, capture.build); if !source::valid_sha256(layout) { return false; }
    let names = ["BaseItemTypes", "ItemClasses", "SkillGems", "GemEffects", "GrantedEffects"]; var table_at: i64[5] = [-1; 5];
    for a, i in sources { if !lineage_artifact(a, language) { return false; } var index = -1; for name, j in names { if name == a.table { index = j; break; } } if index < 0 || table_at[index] >= 0 { return false; } table_at[index] = i; }
    var columns: game::Column[>..] = []; var tables: game::Table[>..] = [];
    for name, i in names {
        let at = columns.len; columns.append(game::schema(2, capture.build, name)); let table, e = game::checked_dat(sources[table_at[i]].raw, columns[at..], 8);
        if e != 0 || table.count > 1000000 { return false; } tables.push(table);
    }
    let base = tables[0]; let classes = tables[1]; let skills = tables[2]; let variants = tables[3]; let effects = tables[4];
    var base_ids = game::RowIndex {}; var variant_ids = game::RowIndex {}; var effect_ids = game::RowIndex {};
    if !base_ids.build(base, base.column("Id")) || !variant_ids.build(variants, variants.column("Id")) || !effect_ids.build(effects, effects.column("Id")) { return false; }
    let skill_owner = skills.column("BaseItemType"); let variant_col = skills.column("GemEffects"); let tier_col = skills.column(gem_header_tier_column); let cast_col = effects.column(gem_header_cast_column);
    if skill_owner.encoding != "ref|out" || variant_col.encoding != "ref|list|ref|out" || tier_col.encoding != "int" || cast_col.encoding != "int" ||
       effects.column("IsSupport").encoding != "bool" || skills.column("IsVaalVariant").encoding != "bool" { return false; }
    var owners = dictionary<i64, i32> {}; for row in skills.count { let owner = lineage_ref(skills, row, "BaseItemType", base.count); if owner < 0 { return false; } let prior = owners.get(owner); if prior { prior = -2; } else { owners.insert(owner, row as i32); } }
    var prefix = str("{\"format\":\"maintainer.gem_field_lineage.v1\",\"topic\":\"gem\",\"untrusted_data\":true,\"publish_authorized\":false,\"proof_scope\":\"native_header_scalar_subprojection_only\",\"build\":"); json::format_string(prefix, capture.build); context_field(prefix, "layout_sha256", layout); context_field(prefix, "draft_sha256", capture.sha256); context_field(prefix, "language", language); prefix.append(",\"sources\":[");
    for name, i in names { if i > 0 { prefix.push(','); } let a = sources[table_at[i]]; prefix.append("{\"table\":"); json::format_string(prefix, name); context_field(prefix, "logical_path", a.logical_path); context_field(prefix, "sha256", a.sha256); format(prefix, ",\"bytes\":", a.raw.len, "}"); } prefix.append("],\"rows\":[");
    const reserve = 240; if prefix.len + reserve > byte_limit { return false; }
    var rows = str(""); var seen = dictionary<const u8[:], bool> {}; var keys = str(""); var ordinal = 0; var offset = 0; var count = 0; var reproduced = 0; var unsupported = 0; var mismatch = 0; var held = 0; var included = 0;
    let parsed = profiling::visit_drafts(drafts, "gem") { id, record, f =>
        ordinal++; if ordinal > capture.records || offset + record.len > drafts.len || drafts[offset..offset + record.len] != record { return false from gem_field_lineage; }
        var args = FieldArgs {}; if !field_args(record, "gem", args, true) { return false from gem_field_lineage; }
        let variant = field_value(args, record, "gem_effect_id").value; let effect = field_value(args, record, "skill_id").value; let key = str(id, "#", variant);
        let start = keys.len; keys.append(key); if !seen.insert(keys[start..], true) { return false from gem_field_lineage; }
        let b = base_ids.lookup(id); let v = variant_ids.lookup(variant); let e = effect_ids.lookup(effect); let c = lineage_ref(base, b, "ItemClass", classes.count); let owner = owners.get(b); let g = if owner { owner } else { -1 };
        let vaal = skills.cells(g, skills.column("IsVaalVariant")); let support = effects.cells(e, effects.column("IsSupport"));
        let cls, cls_ok = classes.text(c, classes.column("Id")); let raw_name = variants.cells(v, variants.column("Name")); let display, display_ok = variants.text(v, variants.column("Name"));
        let base_name, base_name_ok = base.text(b, base.column("Name")); let aliases = field_value(args, record, "base_item_id").present;
        let refs, ok = skills.list(g, variant_col); var slot = -1; var matches = 0; var valid_refs = ok;
        if ok { for i in refs.count { let r = refs.integer(i); if refs.missing(i) || r < 0 || r >= variants.count { valid_refs = false; } else if r == v { slot = i; matches++; } } }
        let identity = field_identity("gem", key, record) && b >= 0 && g >= 0 && v >= 0 && e >= 0 && c >= 0 && cls_ok && skill_gem_class(cls) && cls == field_value(args, record, "class_id").value &&
            !vaal.missing(0) && vaal.integer(0) == 0 && !support.missing(0) && (support.integer(0) == 0 || support.integer(0) == 1) && valid_refs && matches == 1 && lineage_ref(variants, v, "GrantedEffect", effects.count) == e &&
            (display_ok || raw_name.missing(0)) && aliases == (display.len > 0) && find(display, "[DNT") < 0 && base_name_ok && base_name.len > 0 && find(base_name, "[DNT") < 0 && find(base_name, "[UNUSED") < 0;
        for name in args.names {
            if contains(["metadata_id", "base_item_id", "class_id", "rarity_id", "name", "gem_effect_id", "skill_id"], name) { continue; }
            count++; let value = field_value(args, record, name); let tier = name == "gem_tier"; let cast = name == "cast_time";
            var status: const u8[:] = "unsupported"; var rendered = str(""); var raw_value: i64 = -1;
            if !tier && !cast { unsupported++; }
            else if !identity { held++; status = "held"; }
            else {
                let table = if tier { skills } else { effects }; let row = if tier { g } else { e }; let col = if tier { tier_col } else { cast_col }; let cell = table.cells(row, col);
                if cell.missing(0) || cell.integer(0) < 0 || (cast && support.integer(0) != 0) { held++; status = "held"; }
                else { raw_value = cell.integer(0); rendered.append(if tier { str(gem_header_tier(skills, g)) } else { gem_header_cast_time(effects, e) }); if rendered == value.value { reproduced++; status = "native_source_reproduced"; } else { mismatch++; status = "mismatch"; } }
            }
            if included >= limit { continue; }
            var row = str("{\"entity\":"); json::format_string(row, str("Gem:", key)); context_field(row, "field", name); context_field(row, "status", status); context_field(row, "draft_value", value.value); format(row, ",\"record\":", ordinal, ",\"draft_start_byte\":", offset + value.range.start, ",\"draft_end_byte\":", offset + value.range.end);
            if (tier || cast) && identity && raw_value >= 0 {
                let table = if tier { skills } else { effects }; let r = if tier { g } else { e }; let col = if tier { tier_col } else { cast_col }; let table_name = if tier { names[2] } else { names[4] }; let at = 4 + r * table.width + col.offset;
                context_field(row, "source_table", table_name); context_field(row, "source_column", col.name); context_field(row, "source_sha256", sources[table_at[if tier { 2 } else { 4 }]].sha256); context_field(row, "rendered_value", rendered);
                format(row, ",\"source_start_byte\":", at, ",\"source_end_byte\":", at + col.size, ",\"raw_value\":", raw_value, ",\"scale\":", if tier { 1 } else { 1000 }, ",\"variant_slot\":", slot, ",\"identity_witnesses\":[");
                lineage_witness(row, names[0], base, b, base.column("Id")); row.push(','); lineage_witness(row, names[0], base, b, base.column("ItemClass")); row.push(','); lineage_witness(row, names[1], classes, c, classes.column("Id")); row.push(','); lineage_witness(row, names[2], skills, g, skill_owner); row.push(','); lineage_witness(row, names[2], skills, g, variant_col); row.push(','); lineage_witness(row, names[3], variants, v, variants.column("Id")); row.push(','); lineage_witness(row, names[3], variants, v, variants.column("GrantedEffect")); row.push(','); lineage_witness(row, names[4], effects, e, effects.column("Id")); row.push(','); lineage_witness(row, names[4], effects, e, effects.column("IsSupport")); row.push(']');
                let ref_at = skills.base + game::pointer(skills.data, 4 + g * skills.width + variant_col.offset + skills.word, skills.word) + slot * variant_col.element; format(row, ",\"variant_reference_start_byte\":", ref_at, ",\"variant_reference_end_byte\":", ref_at + variant_col.element);
            }
            row.push('}'); if prefix.len + rows.len + row.len + reserve + (if rows.len > 0 { 1 } else { 0 }) > byte_limit { continue; } if rows.len > 0 { rows.push(','); } rows.append(row); included++;
        }
        offset += record.len + 2; true
    };
    if !parsed || ordinal != capture.records { return false; }
    let footer = str("],\"coverage\":{\"records\":", ordinal, ",\"numeric_fields\":", count, ",\"source_reproduced\":", reproduced, ",\"unsupported\":", unsupported, ",\"mismatch\":", mismatch, ",\"held\":", held, ",\"included_rows\":", included, ",\"omitted_rows\":", count - included, "}}\n");
    if prefix.len + rows.len + footer.len > byte_limit { return false; } out.append(prefix); out.append(rows); out.append(footer); return true;
}
