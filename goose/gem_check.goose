import std;
import os;

struct GemCheckOptions {
    json:        bool        = false,
    baseline:    const u8[:] = "",
    fail_change: bool        = false,
}

fn gem_summary(out: u8[>..]&, batch: GemBatch&, build: u8[:], warnings: bool) {
    format(out, "PoE 2 ", build, " · ", count_text(batch.records.len), " gems · ", count_text(batch.total("checked")),
        " checked · ", batch.total("internal"), " internal · ", batch.total("review"), " to review · ", batch.total("error"), " errors");
    var reasons: GemCount[>..] = [];
    for row in batch.records {
        if row.status != "review" { continue; }
        for check in row.checks { increase(reasons, check); }
    }
    if reasons.len > 0 {
        out.append("\nMost common findings (may overlap):");
        stable_sort(reasons) { a, b => a.count > b.count };
        for entry in reasons[..min(3, reasons.len)] {
            let count = str(entry.count);
            out.append("\n  ");
            out.push_n(' ', max(0, 4 - count.len));
            format(out, count, "  ", finding_label(entry.key));
        }
    }
    if warnings && batch.warnings > 0 { write_stderr(str(batch.warnings, " rendering warnings. Use --debug for details.\n")); }
    for row in batch.records {
        if row.status == "error" { format(out, "\n  ", row.name, " (", row.metadata, "): ", row.reasons); }
    }
    if batch.total("review") > 0 { out.append("\nAdd --format json -o audit.json to save all findings."); }
}

fn gem_check(options: Selection&, check: GemCheckOptions&, target: u8[:], quiet: bool) {
    if check.fail_change && check.baseline.len == 0 { usage("gem check", "--fail-on-change requires --baseline"); }
    let previous = local_path(check.baseline);
    if target != "-" && check.baseline.len > 0 && (previous == target || destination_state(terminated(target), terminated(previous)) == 2) {
        fail("The audit output must be separate from --baseline");
    }
    var document: u8[>..] = [];
    let config = load_profile(options.config, document);
    let language = language_name(setting(config, "language"));
    var old = GemBaseline {};
    if check.baseline.len > 0 { old.load_previous(previous, language); }
    if target != "-" { check_output(target); }
    let root = table_root(2, options, config);
    var digest: u8[>..] = [];
    let build = pinned_build(root, options.patch, digest);
    if !quiet { write_stderr(str("Checking PoE 2 gems · ", build, " · ", language, "\n")); }
    let client = GemBuild { root, build, language, digest };
    var batch = GemBatch {};
    batch.project_catalogue(client, false, options.debug && !quiet);
    var comparison: u8[>..] = [];
    let changed = check.baseline.len > 0 && compare_gems(old, batch, comparison, quiet);
    publish([0], target, false, quiet) { row, label, out =>
        if check.json { gem_report(out, batch, client, comparison); }
        else { gem_summary(out, batch, build, !options.debug && !quiet); }
    };
    if batch.total("error") > 0 || (check.fail_change && changed) { exit(1); }
}
