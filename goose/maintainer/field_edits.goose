namespace maintainer;
import std;
import json;
import dictionary;
import profiling;
import source;

// Only exact scalar replacements, never submission. Export streams are
// caller-supplied observations, not independently pinned game builds.
const field_max_stream = 256 * 1024 * 1024;
struct FieldRange { start: i64, end: i64, line: i64 }
root struct FieldArgs {
    names: const u8[:][>..] = [], ranges: dictionary<const u8[:], FieldRange> = dictionary<const u8[:], FieldRange> {},
}
struct FieldValue { value: const u8[:], present: bool = false, range: FieldRange = FieldRange { 0, 0, 0 } }
struct DraftPosition { number: i64, offset: i64 }
struct FieldRecord {
    key:  const u8[:], old: const u8[:], fresh: const u8[:], old_pos: DraftPosition, new_pos: DraftPosition,
    page: i32 = -1, matches: i32 = 0, direct: bool = false, partial: i32 = -1, partial_matches: i32 = 0, next_base: i32 = -1,
}
struct FieldWikiPage {
    title: const u8[:], pageid: i64, latest: i64, revision: i64, offset: i64, size: i64, reason: const u8[:], digest: const u8[:],
}
struct FieldCoverage {
    records:        i64 = 0, additions: i64 = 0, removals: i64 = 0, rows: i64 = 0, included: i64 = 0, limit_omitted: i64 = 0,
    budget_omitted: i64 = 0, eligible: i64 = 0, proposals: i64 = 0, unresolved: i64 = 0, held: i64 = 0,
}
fn field_box(topic: u8[:]) -> GameBox {
    return if topic == "mod" { GameBox.Modifier } else if topic == "passive" { GameBox.Passive } else { GameBox.Item };
}
fn field_kind(topic: u8[:]) -> const u8[:] {
    return if topic == "gem" { "Gem:" } else if topic == "mod" { "Modifier:" } else if topic == "passive" { "Passive:" } else { "Item:" };
}
fn field_entity_key(topic: u8[:], key: u8[:]) -> bool {
    if topic == "gem" { let base, variant, found = split_once(key, '#'); return found && game_metadata(base) && game_id_token(variant); }
    return if topic == "item" { game_metadata(key) } else { game_id_token(key) };
}
fn field_args(text: u8[:], topic: u8[:], args: FieldArgs&, draft: bool = false) -> bool {
    var selected = default<WikiSpan>(); var count = 0;
    let balanced = each_construct(text, true, draft) { span =>
        if span.kind == WikiKind.Template && game_box(text[span.head_start..span.head_end]) == field_box(topic) {
            count++; if span.top && !span.ambiguous && !span.dynamic { selected = span; }
        }
    };
    if !balanced || count != 1 || selected.end <= selected.start || (draft && (selected.start != 0 || selected.end != text.len)) { return false; }
    var valid = true;
    let parsed = each_argument(text, selected, draft) { arg =>
        let key = trim(text[arg.key_start..arg.key_end]); let raw = text[arg.value_start..arg.value_end]; let value = trim(raw);
        let before = raw.len - trim_start(raw).len; let start = arg.value_start + before;
        let line = arg.line + wiki_lines(text[arg.start..arg.value_start]) + wiki_lines(raw[..before]);
        if !arg.named || key.len == 0 { valid = false; }
        for c in key { if !ascii::is_alnum(c) && c != '_' && c != '-' && c != ' ' { valid = false; } }
        if valid {
            if !args.ranges.insert(key, FieldRange { start, start + value.len, line }) { valid = false; }
            else { args.names.push(key); }
        }
    };
    return parsed && valid;
}
fn field_value(args: FieldArgs&, text: u8[:], key: u8[:]) -> FieldValue {
    let found = args.ranges.get(key); return if found { FieldValue { text[found.start..found.end], true, found } } else { FieldValue { text[..0] } };
}
fn field_equal(a: FieldValue, b: FieldValue) -> bool { return a.present == b.present && (!a.present || a.value == b.value); }
fn field_identity(topic: u8[:], key: u8[:], text: u8[:]) -> bool {
    let title = if topic == "mod" { "Modifier:Draft" } else if topic == "passive" { "Passive Skill:Draft" } else { "Draft" };
    var facts = profiling::Facts {}; var evidence = str("");
    if !scan_game_page(facts, evidence, title, 1, text, true) { return false; }
    let wanted = str(field_kind(topic), key); var matches = 0;
    for row in split(evidence, '\n') {
        if row.len == 0 { continue; } let f = split(row, '\t'); if f.len != 7 { return false; }
        if f[1] == "game identity unresolved" { return false; }
        if f[1] == "game identity" { if f[2] != wanted || f[6] != "direct" { return false; } matches++; }
    }
    return matches == 1;
}
fn field_numeric(value: u8[:], decimal: bool, signed: bool) -> bool {
    if value.len == 0 || value.len > 16 { return false; }
    var i = 0; if value[0] == '-' { if !signed { return false; } i++; }
    var digits = 0; while i < value.len && ascii::is_digit(value[i]) { i++; digits++; }
    if digits == 0 { return false; } if i == value.len { return true; }
    if !decimal || value[i] != '.' { return false; } i++; let start = i;
    while i < value.len && ascii::is_digit(value[i]) { i++; }
    return i == value.len && i > start && i - start <= 6;
}
fn field_same(a: FieldArgs&, left: u8[:], b: FieldArgs&, right: u8[:], wiki: FieldArgs&, current: u8[:], key: u8[:]) -> bool {
    let x = field_value(a, left, key); let y = field_value(b, right, key); let z = field_value(wiki, current, key);
    return x.present && x.value.len > 0 && field_equal(x, y) && field_equal(x, z);
}
fn field_guard(topic: u8[:], name: u8[:], old: FieldValue, fresh: FieldValue, a: FieldArgs&, left: u8[:], b: FieldArgs&, right: u8[:], wiki: FieldArgs&, current: u8[:]) -> const u8[:] {
    if !old.present || !fresh.present { return "field insertion or deletion requires review"; }
    var decimal = false; var signed = false; var permitted = false; var pair = str(""); var minimum = false;
    if topic == "item" {
        if !field_same(a, left, b, right, wiki, current, "class_id") { return "item class differs or is missing"; }
        permitted = contains(["required_level", "required_strength", "required_dexterity", "required_intelligence", "block"], name);
        if contains(["weapon_range", "attack_speed", "critical_strike_chance", "reload_time", "movement_speed"], name) {
            permitted = true; decimal = true; signed = name == "movement_speed";
        }
        let base, side, has = split_once(name, "_min"); let upper, tail, max_side = split_once(name, "_max");
        let range = if has && side.len == 0 { base } else if max_side && tail.len == 0 { upper } else { "" };
        if contains(["physical_damage", "armour", "evasion", "energy_shield", "ward"], range) {
            permitted = true; minimum = has; format(pair, range, if minimum { "_max" } else { "_min" });
        }
    } else if topic == "gem" {
        if !field_same(a, left, b, right, wiki, current, "class_id") || !field_same(a, left, b, right, wiki, current, "skill_id") { return "gem class or skill identity differs"; }
        permitted = name == "cast_time" || name == "gem_tier"; decimal = name == "cast_time";
    } else {
        let slot, suffix, has = split_once(name, '_');
        if has && game_numbered(slot, "stat", "") && ((topic == "mod" && (suffix == "min" || suffix == "max")) || (topic == "passive" && suffix == "value")) {
            permitted = true; signed = true; let stat_key = str(slot, "_id");
            if !game_id_token(field_value(a, left, stat_key).value, true) || !field_same(a, left, b, right, wiki, current, stat_key) { return "stat slot identity differs or is dynamic"; }
            if !field_equal(field_value(b, right, "stat_text"), field_value(wiki, current, "stat_text")) { return "dependent stat text requires review"; }
            if topic == "mod" { minimum = suffix == "min"; format(pair, slot, if minimum { "_max" } else { "_min" }); }
        }
    }
    if !permitted { return "not an allowlisted scalar field"; }
    if !field_numeric(old.value, decimal, signed) || !field_numeric(fresh.value, decimal, signed) { return "non-numeric or unsupported scalar spelling"; }
    if pair.len > 0 {
        let prior = field_value(a, left, pair); let next = field_value(b, right, pair); let actual = field_value(wiki, current, pair);
        if !prior.present || !next.present || !actual.present || (!field_equal(prior, actual) && !field_equal(next, actual)) { return "companion range differs or is missing"; }
        if !field_numeric(prior.value, false, signed) || !field_numeric(next.value, false, signed) || !field_numeric(actual.value, false, signed) { return "companion range is not a supported numeric value"; }
        let x, x_ok = parse_int(fresh.value); let y, y_ok = parse_int(actual.value); let z, z_ok = parse_int(next.value);
        let old_bound, old_ok = parse_int(old.value); let old_pair, pair_ok = parse_int(prior.value);
        if !x_ok || !y_ok || !z_ok || !old_ok || !pair_ok || (if minimum { x > y || x > z || old_bound > old_pair } else { x < y || x < z || old_bound < old_pair }) { return "replacement could invalidate a range"; }
    }
    return "";
}
fn field_json_value(out: u8[>..]&, label: u8[:], v: FieldValue, position: DraftPosition = DraftPosition { 0, 0 }) {
    out.push(','); json::format_key(out, label);
    if !v.present { out.append("null"); return; }
    out.append("{\"value\":"); json::format_string(out, v.value);
    if position.number > 0 { format(out, ",\"record\":", position.number, ",\"record_start_byte\":", position.offset, ",\"stream_start_byte\":", position.offset + v.range.start, ",\"stream_end_byte\":", position.offset + v.range.end); }
    format(out, ",\"start_byte\":", v.range.start, ",\"end_byte\":", v.range.end, ",\"line\":", v.range.line, "}");
}
fn field_footer(out: u8[>..]&, c: FieldCoverage) {
    format(out, "],\"coverage\":{\"changed_records\":", c.records, ",\"added_records\":", c.additions, ",\"removed_records\":", c.removals,
        ",\"review_rows\":", c.rows, ",\"included_rows\":", c.included, ",\"row_limit_omitted\":", c.limit_omitted, ",\"budget_omitted\":", c.budget_omitted,
        ",\"eligible_replacements\":", c.eligible, ",\"included_replacements\":", c.proposals, ",\"unresolved_rows\":", c.unresolved, ",\"held_rows\":", c.held, "}}\n");
}
fn field_api_pages<F>(snapshots: const u8[:][:]) -> bool {
    if snapshots.len == 0 || snapshots.len > 4096 { return false; }
    var ids = dictionary<i64, bool> {}; var revisions = dictionary<i64, bool> {}; var titles = dictionary<const u8[:], bool> {}; var names = str(""); var total = 0;
    for raw in snapshots {
        total += raw.len; if raw.len > context_max_snapshot || total > context_max_batch || !source::valid_utf8(raw) { return false; }
        var accepted = true;
        let parsed = profiling::wiki_snapshot_pages_ids(raw, true) { title, ns, pageid, latest, revision, model, content =>
            if accepted {
                if !corpus_namespace(ns) || !wiki_api_title(ns, title) || wiki_title(title) != title || !corpus_model_valid(model) || pageid < 0 || latest < 0 || (latest > 0 && latest < revision) || revision <= 0 ||
                   !source::valid_utf8(content) || content.len > context_max_page || titles.count >= corpus_max_pages || titles.contains(title) || revisions.contains(revision) || (pageid > 0 && ids.contains(pageid)) { accepted = false; }
                else {
                    let at = names.len; names.append(title); titles.insert(names[at..], true); revisions.insert(revision, true); if pageid > 0 { ids.insert(pageid, true); }
                    F(title, ns, pageid, latest, revision, model, content);
                }
            }
        };
        if !parsed || !accepted { return false; }
    }
    return true;
}
fn plan_field_edits(topic: u8[:], old_drafts: u8[:], new_drafts: u8[:], snapshots: const u8[:][:], limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if snapshots.len == 0 || snapshots.len > 4096 { return false; }
    fn no_read(i: i64, raw: u8[>..]&) -> bool { return false; }
    return plan_field_edits_with(topic, old_drafts, new_drafts, snapshots, null, limit, byte_limit, out, no_read);
}
fn plan_active_field_edits<Read>(topic: u8[:], old: u8[:], now: u8[:], g: ActiveGeneration&, limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if g.failed { return false; }
    // All-source provider stages verification before the final packet escapes.
    return plan_field_edits_with(topic, old, now, [], g, limit, byte_limit, out, Read);
}
fn plan_field_edits_with<Read>(topic: u8[:], old_drafts: u8[:], new_drafts: u8[:], snapshots: const u8[:][:], g: ActiveGeneration?, limit: i64, byte_limit: i64, out: u8[>..]&) -> bool {
    if g && snapshots.len > 0 { return false; }
    if !contains(["item", "gem", "mod", "passive"], topic) || old_drafts.len > field_max_stream || new_drafts.len > field_max_stream || !source::valid_utf8(old_drafts) || !source::valid_utf8(new_drafts) || limit < 1 || limit > 1000 || byte_limit < 256 || byte_limit > context_max_bytes { return false; }
    var old = profiling::ItemDrafts {}; var fresh = profiling::ItemDrafts {};
    if !old.index_items(old_drafts, topic) || !fresh.index_items(new_drafts, topic) { return false; }
    var numbers = dictionary<const u8[:], DraftPosition> {}; var offset = 0;
    for id, i in old.ids {
        let p = old.pages.get(id); guard p else { return false; }
        if offset + p.len > old_drafts.len || old_drafts[offset..offset + p.len] != p { return false; }
        numbers.insert(id, DraftPosition { i + 1, offset }); offset += p.len + 2;
    }
    var records: FieldRecord[>..] = []; var changed = dictionary<const u8[:], i32> {}; var bases = dictionary<const u8[:], i32> {}; var coverage = FieldCoverage {};
    fn add(key: u8[:], a: u8[:], b: u8[:], old_pos: DraftPosition, new_pos: DraftPosition) {
        let id = records.len as i32; var next: i32 = -1;
        if topic == "gem" { let base, variant, has = split_once(key, '#'); let head: i32& = bases.get_or_insert(base, -1); next = head; head = id; }
        changed.insert(key, id); records.push(FieldRecord { key: key, old: a, fresh: b, old_pos: old_pos, new_pos: new_pos, next_base: next }); coverage.records++;
        if old_pos.number == 0 { coverage.additions++; } if new_pos.number == 0 { coverage.removals++; }
    }
    offset = 0;
    for id, i in fresh.ids {
        let b = fresh.pages.get(id); guard b else { return false; }
        if offset + b.len > new_drafts.len || new_drafts[offset..offset + b.len] != b { return false; }
        let pos = DraftPosition { i + 1, offset }; offset += b.len + 2; let a = old.pages.get(id);
        if a { if a != b { let n = numbers.get(id); guard n else { return false; } add(id, a, b, n, pos); } }
        else { add(id, old_drafts[..0], b, DraftPosition { 0, 0 }, pos); }
    }
    for id in old.ids { if !fresh.pages.contains(id) { let a = old.pages.get(id); let n = numbers.get(id); guard a && n else { return false; } add(id, a, new_drafts[..0], n, DraftPosition { 0, 0 }); } }
    var pages: FieldWikiPage[>..] = []; var strings = str(""); var source_bytes = str(""); var accepted = true;
    fn page(canonical: u8[:], ns: i64, pageid: i64, latest: i64, revision: i64, model: u8[:], content: u8[:]) {
        if !accepted || model != "wikitext" || !game_box_namespace(field_box(topic), game_page_namespace(canonical)) { return; }
        var facts = profiling::Facts {}; var evidence = str("");
        if !scan_game_page(facts, evidence, canonical, revision, content) { accepted = false; return; }
        var reason = str(""); var exact = str(""); var direct = false;
        var partials = dictionary<const u8[:], bool> {};
        for row in split(evidence, '\n') {
            if row.len == 0 { continue; } let f = split(row, '\t'); if f.len != 7 { accepted = false; continue; }
            if f[1] == "game identity unresolved" && reason.len == 0 { reason.append(f[2][1..]); }
            if f[1] == "game identity" && starts_with(f[2], field_kind(topic)) { exact.clear(); exact.append(f[2][field_kind(topic).len..]); direct = f[6] == "direct"; }
            if topic == "gem" && (f[1] == "game dependency metadata_id" || f[1] == "game dependency base_item_id") && starts_with(f[2], "Item:") { partials.insert(f[2][5..], true); }
        }
        var page: i32 = -1;
        fn page_id(store_source: bool) -> i32 {
            if page < 0 {
                if strings.len > context_max_batch - canonical.len - reason.len - 64 { accepted = false; return -1; }
                page = pages.len as i32; let title_at = strings.len; strings.append(canonical); let r = strings.len; strings.append(reason);
                pages.push(FieldWikiPage { strings[title_at..r], pageid, latest, revision, 0, 0, strings[r..], strings[..0] });
            }
            if !accepted { return -1; }
            if store_source && pages[page].size == 0 {
                if source_bytes.len > context_max_batch - content.len { accepted = false; return page; }
                pages[page].offset = source_bytes.len; pages[page].size = content.len; source_bytes.append(content);
                let d = strings.len; strings.append(source::sha256_hex(content)); pages[page].digest = strings[d..];
            }
            return page;
        }
        var matched = dictionary<i32, bool> {};
        fn full(key: u8[:], verified: bool) {
            let found = changed.get(key);
            if found && matched.insert(found, true) {
                let record = &records[found]; record.matches++;
                if record.page < 0 { record.page = page_id(true); record.direct = verified; }
            }
        }
        fn partial(base: u8[:]) {
            let head = bases.get(base); if head { var at: i32 = head; while at >= 0 { let record = &records[at]; if matched.insert(at, true) { record.partial_matches++; if record.partial < 0 { record.partial = page_id(false); } } at = record.next_base; } }
        }
        if exact.len > 0 { full(exact, direct && reason.len == 0); }
        else if reason.len > 0 {
            // diagnostic only: a recognized parsed template with a held
            // identity can find records, never authorize a replacement.
            let balanced = each_construct(content, true) { span =>
                if span.kind == WikiKind.Template && game_box(content[span.head_start..span.head_end]) == field_box(topic) {
                    var ids: const u8[:][>..] = []; var variant: const u8[:] = content[..0]; var variants = 0; var gem = false; var unique = false;
                    let parsed = each_argument(content, span) { arg =>
                        if arg.named {
                            let k = trim(content[arg.key_start..arg.key_end]); let v = trim(content[arg.value_start..arg.value_end]);
                            if (k == (if topic == "item" || topic == "gem" { "metadata_id" } else { "id" }) || (topic == "gem" && k == "base_item_id")) && (if topic == "item" || topic == "gem" { game_metadata(v) } else { game_id_token(v) }) { ids.push(v); }
                            if k == "class_id" { gem = contains(["Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"], v); }
                            if k == "rarity_id" && v != "normal" { unique = true; }
                            if k == "gem_effect_id" && game_id_token(v) { variant = v; variants++; }
                        }
                    };
                    if parsed && !unique && !(topic == "item" && gem) { for key in ids { if topic != "gem" { full(key, false); } else if ids.len == 1 && variants == 1 { full(str(key, "#", variant), false); } else { partial(key); } } }
                }
            };
            partials.each() { key, value => partial(key); };
        }
    }
    let scanned = if g { generation_active_pages(g, [], Read) { index, title, ns, pageid, latest, revision, model, content, offset, length => page(title, ns, pageid, latest, revision, model, content); } }
                else { field_api_pages(snapshots, page) };
    if !scanned || !accepted { return false; }
    let prefix = str("{\"format\":\"maintainer.field_edits.v1\",\"topic\":\"", topic, "\",\"untrusted_data\":true,\"publish_authorized\":false,\"draft_provenance\":\"supplied_numbered_streams_unpinned\",\"old_draft_sha256\":\"", source::sha256_hex(old_drafts), "\",\"new_draft_sha256\":\"", source::sha256_hex(new_drafts), "\",\"old_draft_bytes\":", old_drafts.len, ",\"new_draft_bytes\":", new_drafts.len, ",\"byte_limit\":", byte_limit, ",\"rows\":[");
    var rows = str(""); var footer = str(""); field_footer(footer, FieldCoverage { 999999999, 999999999, 999999999, 999999999, 999999999, 999999999, 999999999, 999999999, 999999999, 999999999, 999999999 }); let reserved = footer.len;
    if prefix.len + reserved > byte_limit { return false; }
    fn count_row(proposal: bool, status: u8[:]) -> bool {
        coverage.rows++; if proposal { coverage.eligible++; } if status == "unresolved" { coverage.unresolved++; } if status == "held" { coverage.held++; }
        if coverage.included >= limit { coverage.limit_omitted++; return false; } return true;
    }
    fn emit(row: u8[:], proposal: bool) {
        if prefix.len + reserved + rows.len + row.len + (if rows.len > 0 { 1 } else { 0 }) > byte_limit { coverage.budget_omitted++; return; }
        if rows.len > 0 { rows.push(','); } rows.append(row); coverage.included++; if proposal { coverage.proposals++; }
    }
    for record in records {
        var a = FieldArgs {}; var b = FieldArgs {}; var wiki = FieldArgs {};
        let old_ok = record.old_pos.number == 0 || (record.old.len <= context_max_page && field_args(record.old, topic, a, true));
        let new_ok = record.new_pos.number == 0 || (record.fresh.len <= context_max_page && field_args(record.fresh, topic, b, true));
        let verified = old_ok && new_ok && record.old_pos.number > 0 && record.new_pos.number > 0 && field_identity(topic, record.key, record.old) && field_identity(topic, record.key, record.fresh);
        let chosen = if record.page >= 0 { record.page } else { record.partial };
        let current = if record.matches == 1 && record.page >= 0 { source_bytes[pages[record.page].offset..pages[record.page].offset + pages[record.page].size] } else { source_bytes[..0] };
        let wiki_ok = current.len > 0 && field_args(current, topic, wiki);
        fn row_head(name: u8[:], status: u8[:], reason: u8[:]) -> u8[>..] {
            var row = str("{\"draft_key\":"); json::format_string(row, record.key); row.append(",\"entity\":");
            if !field_entity_key(topic, record.key) { row.append("null"); } else { json::format_string(row, str(field_kind(topic), record.key)); }
            row.append(",\"field\":"); if name.len == 0 { row.append("null"); } else { json::format_string(row, name); }
            context_field(row, "status", status); context_field(row, "reason", reason);
            format(row, ",\"identity_matches\":", record.matches, ",\"partial_identity_matches\":", record.partial_matches, ",\"draft_identity_verified\":", verified, ",\"wiki_direct_identity\":", record.direct && record.matches == 1 && record.partial_matches == 0);
            row.append(",\"page\":");
            if chosen >= 0 && record.matches <= 1 && !(record.matches == 0 && record.partial_matches > 1) {
                let p = pages[chosen]; json::format_string(row, p.title); format(row, ",\"revision\":", p.revision);
                if p.pageid > 0 { format(row, ",\"pageid\":", p.pageid); } if p.latest > 0 { format(row, ",\"captured_latest_revision\":", p.latest); }
                context_field(row, "snapshot_freshness", if p.latest > p.revision { "historical" } else if p.latest == p.revision { "latest_at_capture" } else { "latest_unknown" });
                if p.reason.len > 0 { context_field(row, "mapper_hold", p.reason); } if p.digest.len > 0 { context_field(row, "wiki_source_sha256", p.digest); }
            } else { row.append("null,\"revision\":null"); } return row;
        }
        if !old_ok || !new_ok { if count_row(false, "unresolved") { var row = row_head("", "unresolved", "draft template parameters cannot be verified"); row.append(",\"old\":null,\"new\":null,\"current\":null,\"proposal\":null}"); emit(row, false); } continue; }
        for names, pass in [a.names[..], b.names[..]] { for name in names {
            let before = field_value(a, record.old, name); let after = field_value(b, record.fresh, name);
            if (pass == 1 && before.present) || field_equal(before, after) { continue; }
            let actual = if wiki_ok { field_value(wiki, current, name) } else { FieldValue { current[..0] } };
            var status: const u8[:] = "unresolved"; var reason: const u8[:] = "unverified draft identity"; var proposal = false;
            if record.old_pos.number == 0 || record.new_pos.number == 0 { status = "held"; reason = "record addition or removal requires review"; }
            else if !verified { status = "held"; reason = "draft identity or availability held"; }
            else if record.matches == 0 { if record.partial_matches > 0 { reason = "only partial explicit identity observed"; } else { status = "missing"; reason = "no matching explicit article identity in supplied snapshots"; } }
            else if record.matches != 1 || record.partial_matches > 0 { status = "held"; reason = "multiple articles or partial identities require review"; }
            else if pages[record.page].latest > pages[record.page].revision { status = "held"; reason = "snapshot explicitly records a later page revision"; }
            else if !record.direct || !wiki_ok { status = "held"; reason = "wiki identity or arguments held by mapper"; }
            else if !actual.present { status = "missing"; reason = "wiki argument missing; no insertion proposed"; }
            else if after.present && field_equal(actual, after) { status = "current"; reason = "wiki already equals new draft"; }
            else if before.present && field_equal(actual, before) {
                status = "stale_exact"; let denied = field_guard(topic, name, before, after, a, record.old, b, record.fresh, wiki, current); proposal = denied.len == 0; reason = if proposal { "exact old scalar at verified source span" } else { denied };
            } else { status = "conflict"; reason = "wiki argument differs from both supplied draft values"; }
            if !count_row(proposal, status) { continue; }
            var row = row_head(name, status, reason); field_json_value(row, "old", before, record.old_pos); field_json_value(row, "new", after, record.new_pos); field_json_value(row, "current", actual);
            row.append(",\"proposal\":"); if proposal { format(row, "{\"start_byte\":", actual.range.start, ",\"end_byte\":", actual.range.end, ",\"expected\":"); json::format_string(row, actual.value); row.append(",\"replacement\":"); json::format_string(row, after.value); row.push('}'); } else { row.append("null"); } row.push('}'); emit(row, proposal);
        } }
    }
    footer.clear(); field_footer(footer, coverage); if prefix.len + rows.len + footer.len > byte_limit { return false; } out.append(prefix); out.append(rows); out.append(footer); return true;
}
