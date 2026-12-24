namespace formats;
import std;

// The OT projection uses the effective inherited scalar mapping, not raw
// source lines. Its iterator matches the client declaration order.
fn read_object_stats<Read>(file: KvFile&, raw: u8[:]) -> bool {
    return read_kv_with(file, raw, true, KvRules { extension: ".ot" }, Read);
}

fn each_object_stat<Visit>(file: KvFile&) {
    let section = kv_find_section(file, "Stats");
    if section < 0 { return; }
    var field = file.sections[section].head;
    while field >= 0 {
        let entry = file.fields[field];
        let value = file.values[entry.value];
        if value.kind == KvKind.Scalar && value.assigned {
            let scalar = value.scalar;
            if scalar.kind == KvScalarKind.KvInt && scalar.int_value != 0 ||
                scalar.kind == KvScalarKind.KvFloat && scalar.float_value != 0.0 {
                Visit(entry.key, scalar);
            }
        }
        field = entry.next;
    }
}
