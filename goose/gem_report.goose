import std;
import json;
import dictionary;

// Build identity is all that survives after closing the client tables.
struct GemBuild { root: const u8[:], build: const u8[:], lang: const u8[:], digest: const u8[:] }

// The report owns compact cell addresses, identities and findings. Keep a
// complete page body only for public drafts which will actually be written.
struct GemRecord {
    name:     const u8[:], metadata: const u8[:], effect: const u8[:], variant: const u8[:], kind: const u8[:],
    fields:   GemField[:], findings: const u8[:], checks: const u8[:][:], missing: const u8[:][:],
    internal: const u8[:], status: const u8[:], error: const u8[:], body: const u8[:],
}
struct GemCount { key: const u8[:], count: i64 }
root struct GemBatch {
    bytes:    u8[>..]          = [],
    cells:    GemField[>..]    = [],
    strings:  const u8[:][>..] = [],
    records:  GemRecord[>..]   = [],
    totals:   GemCount[>..]    = [],
    excluded: i64              = 0,
    warnings: i64              = 0,
}

fn increase(counts: GemCount[>..]&, key: const u8[:]) {
    for &entry in counts { if entry.key == key { entry.count++; return; } }
    counts.push(GemCount { key, 1 });
}

fn total(batch: GemBatch&, status: u8[:]) -> i64 {
    for entry in batch.totals { if entry.key == status { return entry.count; } }
    return 0;
}

fn string_pair(out: u8[>..]&, key: u8[:], value: u8[:], nullable: bool = false) {
    json::format_key(out, key);
    out.push(' ');
    if nullable && value.len == 0 { out.append("null"); }
    else { json::format_string(out, value); }
}

fn string_list(out: u8[>..]&, values: const u8[:][:], indent: u8[:]) {
    out.push('[');
    for value, i in values {
        if i > 0 { out.push(','); }
        format(out, "\n", indent, "  ");
        json::format_string(out, value);
    }
    if values.len > 0 { format(out, "\n", indent); }
    out.push(']');
}

fn finding_json(out: u8[>..]&, audit: GemAudit&) {
    out.push('[');
    for item, i in audit.items {
        if i > 0 { out.push(','); }
        out.append("\n        {\n          ");
        string_pair(out, "severity", if item.error { "error" } else { "review" });
        out.append(",\n          ");
        string_pair(out, "check", item.check);
        let end = if i + 1 < audit.items.len { audit.items[i + 1].first } else { audit.details.len };
        for detail in audit.details[item.first..end] {
            out.append(",\n          ");
            json::format_key(out, detail.key);
            out.push(' ');
            match detail.value {
                Text t => { json::format_string(out, t.value); },
                Number n => { format(out, n.value); },
                Texts t => { string_list(out, t.values, "          "); },
                Numbers ns => {
                    out.push('[');
                    for n, j in ns.values {
                        if j > 0 { out.push(','); }
                        format(out, "\n            ", n);
                    }
                    if ns.values.len > 0 { out.append("\n          "); }
                    out.push(']');
                },
            }
        }
        out.append("\n        }");
    }
    if audit.items.len > 0 { out.append("\n      "); }
    out.push(']');
}

fn report_record(out: u8[>..]&, row: GemRecord&) {
    out.append("\n    {\n      ");
    string_pair(out, "name", row.name);
    out.append(",\n      ");
    string_pair(out, "id", row.metadata);
    out.append(",\n      ");
    string_pair(out, "effect", row.effect, true);
    out.append(",\n      ");
    string_pair(out, "variant", row.variant, true);
    if row.fields.len > 0 {
        out.append(",\n      \"fields\": {");
        for f, i in row.fields {
            if i > 0 { out.push(','); }
            out.append("\n        ");
            string_pair(out, f.key, f.value);
        }
        out.append("\n      }");
    }
    out.append(",\n      ");
    string_pair(out, "game_class", row.kind);
    out.append(",\n      \"findings\": ");
    out.append(row.findings);
    if row.missing.len > 0 {
        out.append(",\n      \"untranslated_stats\": ");
        string_list(out, row.missing, "      ");
    }
    if row.internal.len > 0 {
        out.append(",\n      ");
        string_pair(out, "internal_reason", row.internal);
    }
    out.append(",\n      ");
    string_pair(out, "status", row.status);
    out.append("\n    }");
}

fn gem_report(out: u8[>..]&, batch: GemBatch&, client: GemBuild&, comparison: u8[:] = "") {
    out.append("{\n  \"audit_version\": 2,\n  ");
    string_pair(out, "build", client.build);
    out.append(",\n  ");
    string_pair(out, "bundle_index_sha256", client.digest);
    out.append(",\n  ");
    string_pair(out, "pypoe_version", embed_file("../.cache/goose/pypoe-version"));
    out.append(",\n  ");
    string_pair(out, "language", client.lang);
    format(out, ",\n  \"excluded_internal_or_unnamed\": ", batch.excluded, ",\n  \"counts\": {");
    for tally, i in batch.totals {
        if i > 0 { out.push(','); }
        out.append("\n    ");
        json::format_key(out, tally.key);
        format(out, " ", tally.count);
    }
    out.append("\n  },\n  \"records\": [");
    for &row, i in batch.records {
        if i > 0 { out.push(','); }
        report_record(out, row);
    }
    out.append("\n  ]");
    if comparison.len > 0 { out.append(",\n  \"comparison\": "); out.append(comparison); }
    out.append("\n}");
}
