import std;
import os;
import dictionary;

// Finish every sibling before making a base available. If one fails, discard
// the pending records and report the base once, preserving its source position.
fn collect_variant(batch: GemBatch&, pending: GemRecord[>..]&, data: SkillData&, pick: GemChoice,
                   resources: GemResources&, keep_drafts: bool, debug: bool, err: u8[>..]&) -> bool {
    var page = SkillPage {};
    var levels = GemLevels {};
    var audit = GemAudit {};
    if !project_gem(data, pick, resources, page, levels, audit) { err.append(page.error); return false; }
    batch.warnings += page.warnings.len;
    if debug { for warning in page.warnings { write_stderr(str("Warning: ", warning, "\n")); } }
    let body = gem_format_fields(page.fields);
    let first = batch.cells.len;
    if !audit.rendered(page, body, batch.cells, batch.bytes) { err.append(page.error); return false; }
    let fields = batch.cells[first..];
    let name = gem_value(fields, "name");
    let metadata = gem_value(fields, "metadata_id");
    let variant = gem_value(fields, "gem_effect_id");
    let effect = gem_value(fields, "skill_id");
    let kind = gem_value(fields, "class_id");
    let id = if metadata.len == 0 { gem_value(fields, "base_item_id") } else { metadata };
    if name.len == 0 { format(err, "Missing gem name for ", id); return false; }
    let status = if audit.failed { "error" } else if audit.internal.len > 0 { "internal" }
        else if audit.items.len > 0 { "review" } else { "checked" };
    let start = batch.bytes.len;
    finding_json(batch.bytes, audit);
    let findings = batch.bytes[start..];
    let at = batch.strings.len;
    for item in audit.items { batch.strings.push(item.check); }
    let checks = batch.strings[at..];
    let missing = batch.strings.len;
    for stat in page.missing { batch.strings.push(retain(batch.bytes, stat)); }
    let text = if keep_drafts && status != "internal" && status != "error" { retain(batch.bytes, body) } else { "" };
    pending.push(GemRecord { name, id, effect, variant, kind, fields, findings, checks,
        batch.strings[missing..], retain(batch.bytes, audit.internal), status,
        if audit.failed { retain(batch.bytes, audit.reasons) } else { "" }, text });
    return true;
}

fn projection_failed(batch: GemBatch&, name: u8[:], metadata: u8[:], kind: u8[:], error: u8[:]) {
    var audit = GemAudit {};
    let message = retain(batch.bytes, str("ValueError: ", error));
    audit.finding("projection_failed", message, true);
    audit.detail("message", message);
    let first = batch.bytes.len;
    finding_json(batch.bytes, audit);
    let findings = batch.bytes[first..];
    batch.records.push(GemRecord { retain(batch.bytes, name), retain(batch.bytes, metadata), "", "",
        retain(batch.bytes, kind), batch.cells[..0], findings, batch.strings[..0], batch.strings[..0], "", "error", message, "" });
}

fn project_catalogue(batch: GemBatch&, client: GemBuild&, keep_drafts: bool, debug: bool) {
    var err:     u8[>..]        = [];
    var choices: GemChoice[>..] = [];
    var tables = storage::Index {};
    var plan = GemTablePlan { tables };
    var d = GemData { client.root, client.build, client.lang };
    if !plan.gem_catalogue(d, err) || !select_gems(d, "", "", choices, batch.excluded, err) { fail(err); }
    let base = gem_table(d, "BaseItemTypes");
    let classes = gem_table(d, "ItemClasses");
    var index = SkillIndex {};
    var cache = storage::BlockCache { root: d.root };
    var files = storage::Index { cache: cache };
    var book = game::Descriptions {};
    var links = game::Links {};
    let resources = GemResources { index, files, book, links };
    if !plan.prepare_gems(d, choices, resources, err) { fail(err); }
    let data = skill_data(d, index);
    var committed = dictionary<const u8[:], bool> {};
    var has_skills = false;
    var start = 0;
    while start < choices.len {
        let row = choices[start].base;
        var end = start + 1;
        while end < choices.len && choices[end].base == row { end++; }
        let siblings = choices[start..end];
        start = end;
        let name = gem_text(base, row, "Name");
        let metadata = gem_text(base, row, "Id");
        let kind = gem_text(classes, gem_ref(base, row, "ItemClass"), "Id");
        if skill_gem_class(kind) { has_skills = true; }
        var pending: GemRecord[>..] = [];
        var failure: u8[>..]        = [];
        if debug { write_stderr(str("Processing item with rowid ", row, ": ", name, "\n")); }
        for pick in siblings {
            if pick.issue.len > 0 {
                failure.append(pick.issue);
                if pick.issue == "Unsupported SkillGems item class" { format(failure, " ", gem_repr(kind)); }
                break;
            }
            let variant = if pick.variant < 0 { str("") } else { gem_text(data.variants, pick.variant, "Id") };
            if (any(pending) { it.variant == variant }) { format(failure, "Ambiguous source variant ", variant); break; }
            if committed.contains(str(metadata, "\x00", variant)) {
                format(failure, "Duplicate export (", gem_repr(metadata), ", ", if variant.len > 0 { gem_repr(variant) } else { str("None") }, ")");
                break;
            }
            if !collect_variant(batch, pending, data, pick, resources, keep_drafts, debug, failure) {
                if failure.len == 0 { failure.append("No generated infobox"); }
                break;
            }
        }
        if failure.len > 0 { batch.projection_failed(name, metadata, kind, failure); continue; }
        for item in pending {
            committed.insert(retain(batch.bytes, str(item.metadata, "\x00", item.variant)), true);
            batch.records.push(item);
        }
    }
    if !has_skills { fail("No named skill gems in this build; cannot audit the export"); }
    for row in batch.records { increase(batch.totals, row.status); }
}

fn gem_filename(name: u8[:], ordinal: i64, review: bool) -> u8[>..] {
    let safe = filename(name);
    var first = 0;
    while first < safe.len && contains(" .", safe[first]) { first++; }
    var out: u8[>..] = [];
    var count = 0;
    each_utf8(safe[first..]) { cp =>
        if count < 55 { push_utf8(out, cp); count++; }
    };
    var end = out.len;
    while end > 0 && contains(" .", out[end - 1]) { end--; }
    var label = if end > 0 { str(out[..end]) } else { str("Gem") };
    label.append(" (");
    let number = str(ordinal);
    for i in max(0, 4 - number.len) { label.push('0'); }
    format(label, number, if review { ") - review.wiki" } else { ").wiki" });
    return label;
}

struct GemFile { row: i64, ordinal: i64 }

fn export_all_gems(client: GemBuild&, target: u8[:], quiet: bool, debug: bool) {
    if !quiet { write_stderr("Building gems and checking client values…\n"); }
    var batch = GemBatch {};
    batch.project_catalogue(client, true, debug && !quiet);
    var failed = dictionary<const u8[:], bool> {};
    for row in batch.records { if row.status == "error" { failed.insert(row.metadata, true); } }
    var jobs: GemFile[>..] = [];
    var held = 0;
    for row, i in batch.records {
        if row.status == "internal" || failed.contains(row.metadata) { continue; }
        if row.status == "review" { held++; }
        jobs.push(GemFile { i, jobs.len + 1 });
    }
    let count = jobs.len;
    jobs.push(GemFile { -1, 0 });
    publish(jobs[..], target, true, true) { job, label, draft =>
        if job.row < 0 {
            label.append("gems.json");
            gem_report(draft, batch, client);
        } else {
            let item .= batch.records[job.row];
            label.append(gem_filename(item.name, job.ordinal, item.status == "review"));
            draft.append(item.body);
        }
        draft.push('\n');
    };
    if held > 0 {
        write_stderr(str("Review needed: ", count_text(held), " of ", count_text(count), " gem drafts. Check ", target, "/gems.json for details.\n"));
    }
    if !quiet { write_stderr(str("Saved ", count_text(count), " gem drafts in ", target, ". Check gems.json before publishing.\n")); }
    if batch.total("error") > 0 || count == 0 {
        if !quiet { write_stderr(str("Incomplete export. Check ", target, "/gems.json for missing gems.\n")); }
        exit(1);
    }
}

fn gem_export(options: Selection&, query: u8[:], effect: u8[:], target: u8[:], quiet: bool) {
    let every = query.len == 0;
    if every && destination_state(terminated(target), terminated("")) == 1 { fail(str("Gem output already exists: ", target)); }
    var document: u8[>..] = [];
    var config = Profile {};
    if options.config.len > 0 || options.language.len == 0 || options.root.len == 0 { config = load_profile(options.config, document); }
    let root = table_root(2, options, config);
    var digest: u8[>..] = [];
    let build = pinned_build(root, options.patch, digest);
    let language = language_name(if options.language.len > 0 { options.language } else { setting(config, "language") });
    let client = GemBuild { root, build, language, digest };
    if every { export_all_gems(client, target, quiet, options.debug); return; }
    var err:     u8[>..]        = [];
    var choices: GemChoice[>..] = [];
    var skipped = 0;
    var tables = storage::Index {};
    var plan = GemTablePlan { tables };
    var d = GemData { client.root, client.build, client.lang };
    if !plan.gem_catalogue(d, err) || !select_gems(d, query, effect, choices, skipped, err) { fail(err); }
    if target != "-" { check_output(target); }
    var index = SkillIndex {};
    var files = storage::Index {};
    var book = game::Descriptions {};
    var links = game::Links {};
    let resources = GemResources { index, files, book, links };
    if !plan.prepare_gems(d, choices, resources, err) { fail(err); }
    let data = skill_data(d, index);
    var drafts = Drafts { [], [] };
    var seen = dictionary<const u8[:], bool> {};
    if options.debug && !quiet {
        let base = gem_table(d, "BaseItemTypes");
        write_stderr(str("Processing item with rowid ", choices[0].base, ": ", gem_text(base, choices[0].base, "Name"), "\n"));
    }
    for choice in choices {
        var levels = GemLevels {};
        var page = SkillPage {};
        var audit = GemAudit {};
        if !project_gem(data, choice, resources, page, levels, audit) { fail(page.error); }
        if !quiet { for warning in page.warnings { write_stderr(str("Warning: ", warning, "\n")); } }
        let fields = page.fields[..];
        let variant = gem_value(fields, "gem_effect_id");
        let label = str(gem_value(fields, "name"), " (", if variant.len > 0 { variant } else { gem_value(fields, "metadata_id") }, ")");
        let body = gem_format_fields(fields);
        var decoded: GemField[>..] = [];
        var bytes:   u8[>..]       = [];
        if !audit.rendered(page, body, decoded, bytes, false) { fail(page.error); }
        if audit.failed { fail(str(label, ": ", audit.reasons)); }
        if seen.contains(variant) { fail(str("Unexpected or duplicate gem variant ", gem_repr(variant))); }
        seen.insert(retain(drafts.text, variant), true);
        page_review(drafts, "gem", body, audit.reasons, label);
    }
    report_reviews(drafts, true);
    publish(drafts.pages[..], target, false, quiet) { p, label, draft => draft.append(p.body); };
}
