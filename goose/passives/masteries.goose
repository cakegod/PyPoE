import std;
import dictionary;
import regex;
import os;
import json;
import wiki;
import batch;
import records;
import drafts;
import settings;
import profile;
import tables.tables;
import discovery;
import maps.exporter;
import modules;
import stat_lines;
import equipment;
import quantifiers;
import modifiers.exporter;
import tables.table_json;
import tables.table_parquet;
import names;
import snapshot;
import guide;

// PoE 1 passive masteries: PassiveSkillMasteryGroups with their art and
// PassiveSkillMasteryEffects, rendered like Python's MasteryParser.

fn mastery_lua_quote(out: u8[>..]&, text: u8[:]) {
    out.push(34);
    for c in text {
        if c < 32 || c == 127 || c == 34 || c == 92 {
            out.push(92);
            let n = c as i64;
            let hundreds = (n / 100) as u8;
            let tens = ((n / 10) % 10) as u8;
            let ones = (n % 10) as u8;
            out.push('0' + hundreds);
            out.push('0' + tens);
            out.push('0' + ones);
        } else { out.push(c); }
    }
    out.push(34);
}

fn mastery_put(b: u8[>..]&, lua: bool, key: u8[:], value: u8[:]) {
    if lua {
        b.append("    [");
        mastery_lua_quote(b, key);
        b.append("] = ");
        mastery_lua_quote(b, value);
        b.append(",\n");
        return;
    }
    b.push('|');
    b.append(key);
    for j in max(0, 24 - key.len) { b.push(' '); }
    b.push('=');
    var text: u8[>..] = [];
    if find(value, "{{") >= 0 || find(value, "[[") >= 0 { text.append(value); }
    else { format_replaced(text, value, "|", "{{!}}"); }
    if text.len == 0 || text[0] != 10 { b.push(' '); }
    b.append(text);
    b.push(10);
}

fn mastery_icon_name(path: u8[:]) -> u8[>..] {
    let parts = split(path, '/');
    let base = parts[parts.len - 1];
    if ends_with(base, ".dds") { return str(base[..base.len - 4]); }
    return str(base);
}

// Python's _write_dds sanitizes the destination file name before publishing.
fn mastery_icon_file(icon: u8[:]) -> u8[>..] {
    let name = str(icon, " mastery icon.dds");
    var out: u8[>..] = [];
    var quotes = 0;
    for c in name {
        if c == 34 {
            quotes++;
            if quotes <= 2 { out.push(39); } else { out.push(c); }
        } else if c == 9 { continue; }
        else if c == ':' { out.push('_'); }
        else { out.push(c); }
    }
    return out;
}

fn mastery_repr(out: u8[>..]&, value: u8[:]) {
    let single = find(value, "'") < 0 || find(value, "\"") >= 0;
    let quote: u8 = if single { 39 } else { 34 };
    out.push(quote);
    for c in value {
        if c == quote || c == 92 { out.push(92); out.push(c); }
        else if c == 10 { out.append("\\n"); }
        else if c == 13 { out.append("\\r"); }
        else if c == 9 { out.append("\\t"); }
        else if c < 32 || c == 127 {
            out.append("\\x");
            let hex = "0123456789abcdef";
            out.push(hex[c / 16]);
            out.push(hex[c % 16]);
        } else { out.push(c); }
    }
    out.push(quote);
}

fn mastery_partial(missing: const u8[:][:]) {
    var labels: u8[>..] = [];
    for term in missing {
        if labels.len > 0 { labels.append(", "); }
        mastery_repr(labels, term);
    }
    fail(str("No match for ", labels, ". Refusing a partial export."));
}

fn mastery_mode(r: WikiRequest&, rows: RowOptions&) -> i64 {
    validate_selection(r, rows, false, r.filter.len > 0);
    if r.ids.len > 0 { return 1; }
    if r.names.len > 0 { return 0; }
    return 2;
}

fn mastery_load(root: u8[:], build: u8[:], lang: u8[:], data: u8[>..]&, fields: game::Column[>..]&, loaded: game::Table[>..]&, index: storage::Index&) {
    let tables: const u8[:][] = ["PassiveSkillMasteryGroups", "PassiveSkills", "PassiveSkillMasteryArt", "PassiveSkillMasteryEffects", "Stats"];
    var paths: u8[][>..] = [];
    for table in tables { paths.push(item_path(1, lang, table)); }
    if lang != "English" { for table in tables { paths.push(item_path(1, "English", table)); } }
    let csd = csd_path(true, "passive_skill_stat_descriptions.csd");
    paths.push(copy(csd));
    paths.push(csd_path(true, "stat_descriptions.csd"));
    if !storage::index_data(root, paths[..], index, paths.len) { fail("Cannot read mastery index."); }
    for table, j in tables {
        let start = fields.len;
        fields.append(game::schema(1, build, table));
        let cols = fields[start..];
        var raw: u8[>..] = [];
        var present = false;
        var ok = storage::load_checked(root, item_path(1, lang, table), index, raw, present);
        if !ok && !present && lang != "English" { ok = storage::load_checked(root, item_path(1, "English", table), index, raw, present); }
        if !ok && (present || j < 2) { fail(str("Cannot read ", table)); }
        if !ok { loaded.push(game::Table { "", cols, 8, 0, 0, 0 }); continue; }
        loaded.push(opened(retain(data, raw), cols, table));
    }
}

fn mastery_batch(root: u8[:], build: u8[:], lang: u8[:], job: BatchPages&) {
    var none: const u8[:][>..] = [];
    var request = WikiRequest { "mastery", 1, none[..], none[..], none[..], none[..], "", true };
    var options = RowOptions {}; var out = Drafts { [], [] }; var art = Drafts { [], [] };
    mastery_export(root, build, lang, request, options, false, out, art, false, true, job);
}

fn mastery_export(root: u8[:], build: u8[:], lang: u8[:], r: WikiRequest&, rows: RowOptions&, lua: bool, out: Drafts&, art: Drafts&, images: bool, quiet: bool = true, job: BatchPages? = null) {
    let mode = mastery_mode(r, rows);
    var data:   u8[>..]           = [];
    var fields: game::Column[>..] = [];
    var loaded: game::Table[>..]  = [];
    var index = storage::Index {};
    mastery_load(root, build, lang, data, fields, loaded, index);
    let groups = loaded[0];
    let passives = loaded[1];
    let arts = loaded[2];
    let effects = loaded[3];
    let stats = loaded[4];
    let group_id_col = groups.column("Id");
    let passive_name_col = passives.column("Name");
    let passive_group_col = passives.column("MasteryGroup");

    var names_buf: u8[>..] = [];
    var group_names = dictionary<i64, const u8[:]> {};
    for p in passives.count {
        let g = linked(passives, p, passive_group_col);
        if g < 0 || g >= groups.count || group_names.contains(g) { continue; }
        let nm, ok = passives.text(p, passive_name_col);
        let name = if ok { retain(names_buf, nm) } else { retain(names_buf, "") };
        group_names.insert(g, name);
    }

    var candidates: i64[>..] = [];
    if mode == 0 {
        var keys: u8[>..] = [];
        var positions = dictionary<const u8[:], i64> {};
        var missing: const u8[:][>..] = [];
        var found_any = false;
        for term in r.names {
            var matched = false;
            for p in passives.count {
                let nm, ok = passives.text(p, passive_name_col);
                if !ok || nm != term { continue; }
                matched = true;
                found_any = true;
                let g = linked(passives, p, passive_group_col);
                if g < 0 || g >= groups.count { continue; }
                let gid = field_text(groups, g, group_id_col);
                let prev = positions.get(gid);
                if prev {
                    candidates[prev] = g;
                } else {
                    positions.insert(retain(keys, gid), candidates.len);
                    candidates.push(g);
                }
            }
            if !matched { missing.push(term); }
        }
        if missing.len > 0 && found_any { mastery_partial(missing); }
    } else if mode == 1 {
        var missing: const u8[:][>..] = [];
        var found_any = false;
        for term in r.ids {
            var matched = false;
            for g in groups.count {
                if field_text(groups, g, group_id_col) != term { continue; }
                matched = true;
                found_any = true;
                candidates.push(g);
                break;
            }
            if !matched { missing.push(term); }
        }
        if missing.len > 0 && found_any { mastery_partial(missing); }
    } else {
        let start = rows.start;
        let last = if rows.stop == 0 { groups.count } else { min(rows.stop, groups.count) };
        var g = start;
        while g < last { candidates.push(g); g++; }
    }

    var selected: i64[>..] = [];
    if r.filter.len > 0 {
        var error: u8[>..] = [];
        let anchored = starts_with(r.filter, "^");
        let suffix = ends_with(r.filter, "$") && !ends_with(r.filter, "\\$");
        let start_at = if anchored { 1 } else { 0 };
        let end_at = if suffix { r.filter.len - 1 } else { r.filter.len };
        let pattern = regex::compile(r.filter[start_at..end_at], error);
        if error.len > 0 {
            usage("mastery export", str("argument --filter-id: invalid regular expression: ", error));
        }
        for g in candidates {
            let id = field_text(groups, g, group_id_col);
            let a, b = regex::find(pattern, id);
            if a != 0 { continue; }
            if suffix && b != id.len { continue; }
            selected.push(g);
        }
    } else {
        selected.append(candidates);
    }

    if !quiet { write_stderr(str("Found ", selected.len, " masteries, processing...\n")); }
    if selected.len == 0 && !job {
        fail("No matching export. Check the in-game or snapshot spelling and your filters.");
    }

    var book = game::Descriptions {};
    var csd_file: i64 = -1;
    var links = game::Links {};
    if lang == "English" { links.init_links(true); }
    var no_cols: game::Column[>..] = [];
    let strings_tbl = game::Table { "", no_cols[..], 8, 0, 0, 0 };
    var clients = game::RowIndex {};
    var lookups = Quantifiers { root, build, lang, 1, index };
    let ctx = StatContext { true, book, links, strings_tbl, clients, lookups };
    var stat_issues: u8[>..] = [];
    let no_private: const u8[:][] = [];
    let me_col = groups.column("MasteryEffects");
    let art_col = groups.column("Art");
    let effect_id_col = effects.column("Id");
    let effect_stats_col = effects.column("Stats");
    let stats_id_col = stats.column("Id");
    let art_icon_col = arts.column("InactiveIcon");
    let before = out.pages.len;
    for g in selected {
        let name = group_names.get(g);
        guard name else { if job { job.skipped++; } continue; }
        let id = field_text(groups, g, group_id_col);
        var body: u8[>..] = [];
        if lua { body.append("return {\n"); } else { body.append("{{Mastery\n"); }
        mastery_put(body, lua, "id", id);
        mastery_put(body, lua, "name", name);
        let art_row = linked(groups, g, art_col);
        if art_row >= 0 && art_row < arts.count {
            let path, ok = arts.text(art_row, art_icon_col);
            if ok && path.len > 0 {
                let icon = mastery_icon_name(path);
                mastery_put(body, lua, "icon", icon);
                if images {
                    let label = mastery_icon_file(icon);
                    var exists = false;
                    for p in art.pages { if p.label == label { exists = true; break; } }
                    if !exists { page(art, label, path); }
                }
            }
        }
        var valid = true;
        let refs, has_refs = groups.list(g, me_col);
        if has_refs {
            for j in refs.count {
                let eff = refs.integer(j);
                if refs.missing(j) || eff < 0 || eff >= effects.count { valid = false; break; }
                let eff_id, id_ok = effects.text(eff, effect_id_col);
                if !id_ok { valid = false; break; }
                let slot_index = j + 1;
                mastery_put(body, lua, str("effect", slot_index, "_id"), eff_id);
                var sids:  const u8[:][>..] = [];
                var svals: i64[>..]         = [];
                let srefs, has_stats = effects.list(eff, effect_stats_col);
                if has_stats {
                    for k in srefs.count {
                        if srefs.missing(k) { valid = false; break; }
                        let st = srefs.integer(k);
                        if st < 0 || st >= stats.count { valid = false; break; }
                        let sid, sid_ok = stats.text(st, stats_id_col);
                        if !sid_ok || sid.len == 0 { valid = false; break; }
                        let slot = k + 1;
                        let vcol = effects.column(str("Stat", slot, "Value"));
                        let cell = effects.cells(eff, vcol);
                        if cell.count != 1 || cell.missing(0) || !(cell.kind == game::Kind.Signed || cell.kind == game::Kind.Unsigned || cell.kind == game::Kind.Ref) {
                            valid = false;
                            break;
                        }
                        sids.push(retain(names_buf, sid));
                        svals.push(cell.integer(0));
                    }
                }
                if !valid { break; }
                var uniq_ids:  const u8[:][>..] = [];
                var uniq_vals: i64[>..]         = [];
                for sid, k in sids {
                    var found = false;
                    for oid, q in uniq_ids {
                        if oid != sid { continue; }
                        found = true;
                        if uniq_vals[q] != svals[k] { valid = false; }
                        break;
                    }
                    if !valid { break; }
                    if !found { uniq_ids.push(sid); uniq_vals.push(svals[k]); }
                }
                if !valid { break; }
                for sid, k in sids {
                    let slot = k + 1;
                    mastery_put(body, lua, str("effect", slot_index, "_stat", slot, "_id"), sid);
                    mastery_put(body, lua, str("effect", slot_index, "_stat", slot, "_value"), str(svals[k]));
                }
                var stat_arr: game::Stat[>..] = [];
                for sid, k in uniq_ids { stat_arr.push(game::Stat { sid, uniq_vals[k], uniq_vals[k] }); }
                if csd_file < 0 {
                    csd_file = load_csd(book, root, csd_path(true, "passive_skill_stat_descriptions.csd"), lang, index);
                }
                let text = stats_text(ctx, csd_file, stat_arr[..], false, stat_issues, no_private);
                mastery_put(body, lua, str("effect", slot_index, "_stat_text"), text);
            }
        }
        if !valid { if job { job.skipped++; } continue; }
        if lua { body.push('}'); } else { body.append("}}"); }
        if job { job.add_batch_page("Mastery:", id, body, "", false); }
        else { page(out, str("mastery_", filename(id), if lua { ".lua" } else { ".txt" }), body); }
    }
    if !job && out.pages.len == before {
        fail("No matching export. Check the in-game or snapshot spelling and your filters.");
    }
}
