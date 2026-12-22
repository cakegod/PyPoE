// The archive borrows the client's DAT bytes. Record a physical row once,
// while retaining every occurrence of an edge, including missing list slots.
import std;
import .source_walk;
import game from "../game";

struct ArchiveColumn { column: game::Column&, target: const u8[:] }
struct ArchiveTable {
    name:      const u8[:],
    data:      game::Table,
    columns:   (game::Column&)[:],
    identity:  (game::Column&)[:],
    relations: ArchiveColumn[:],
    captured:  i32[:],
}
struct ArchiveRef { table: ArchiveTable&, row: i64 }
struct ArchiveLink { name: const u8[:], many: bool, target: ArchiveTable&, values: game::Cells }
struct ArchiveRecord { ref: ArchiveRef, links: ArchiveLink[:] }
struct ArchiveCommand { command: ArchiveRef, action: ArchiveRef }

enum ArchiveDiagnostic {
    Unresolved { row: ArchiveRef, column: const u8[:] },
    Command { row: ArchiveRef },
    Lengths { row: ArchiveRef, left: const u8[:], right: const u8[:], a: i64, b: i64 },
    Duplicates { row: ArchiveRef, column: const u8[:], keys: i64[:] },
    Axes { row: ArchiveRef, timing: i64[:], primary: i64[:] },
    Outside { row: ArchiveRef, keys: i64[:] },
}

root struct GemArchive {
    tables:      ArchiveTable[>..]        = [],
    columns:     (game::Column&)[>..]     = [],
    relations:   ArchiveColumn[>..]       = [],
    positions:   i32[>..]                 = [],
    rows:        ArchiveRecord[>..]       = [],
    links:       ArchiveLink[>..]         = [],
    variants:    ArchiveRef[>..]          = [],
    commands:    ArchiveCommand[>..]      = [],
    diagnostics: ArchiveDiagnostic..[>..] = [],
    numbers:     i64[>..]                 = [],
}

struct ArchiveReader {
    plan:    GemTablePlan&,
    client:  GemData&,
    archive: GemArchive&,
    index:   SkillIndex&,
    error:   u8[>..]&,
}

// Bind each reachable table once. Raw fields are written in lexical order.
// Resolve the whitelisted subset in DAT order to preserve diagnostic order.
fn source_table(r: ArchiveReader, name: const u8[:]) -> ArchiveTable& {
    let a .= r.archive;
    for &table in a.tables { if table.name == name { return table; } }
    if !r.plan.require_table(r.client, name, r.error) { return false from capture_source; }
    let data = gem_table(r.client, name);
    let at = a.columns.len;
    for &column in data.columns { a.columns.push(column); }
    let fields = a.columns[at..];
    sort(fields) { x, y => compare(x.name, y.name) < 0 };
    let ids = a.columns.len;
    for col in fields {
        if col.kind == game::Kind.Text && !col.many && (col.name == "Id" || col.name == "Text") { a.columns.push(col); }
    }
    let first = a.relations.len;
    each_split(embed_file("../../.cache/goose/gem-relations.tsv"), '\n') { rule =>
        let table, tail, found = split_once(rule, '\t');
        if found && table == name {
            let key, target, valid = split_once(tail, '\t');
            for &column in data.columns {
                if valid && column.name == key && column.kind == game::Kind.Ref {
                    a.relations.push(ArchiveColumn { column, target });
                    break;
                }
            }
        }
    };
    let relations = a.relations[first..];
    sort(relations) { x, y => x.column.offset < y.column.offset };
    return a.tables.push(ArchiveTable { name, data, fields, a.columns[ids..], relations, a.positions[..0] });
}

fn valid_link(link: ArchiveLink&, i: i64) -> bool {
    let n = link.values.integer(i);
    return !link.values.missing(i) && n >= 0 && n < link.target.data.count;
}

fn each_related<F>(record: ArchiveRecord&, key: u8[:]) {
    for &link in record.links {
        if link.name != key { continue; }
        for i in link.values.count {
            if link.valid_link(i) { F(ArchiveRef { link.target, link.values.integer(i) }); }
        }
        return;
    }
}

fn captured(ref: ArchiveRef) -> bool {
    return ref.table.captured.len > 0 && ref.table.captured[ref.row] >= 0;
}

fn capture(r: ArchiveReader, ref: ArchiveRef) -> ArchiveRecord& {
    let a .= r.archive;
    let t .= ref.table;
    if ref.row < 0 || ref.row >= t.data.count {
        format(r.error, "Invalid ", t.name, " row ", ref.row);
        return false from capture_source;
    }
    if t.captured.len == 0 {
        let start = a.positions.len;
        a.positions.push_n(-1, t.data.count);
        t.captured = a.positions[start..];
    }
    if ref.captured() { return a.rows[t.captured[ref.row]]; }
    let first = a.links.len;
    for &relation in t.relations {
        let col .= relation.column;
        let cells, ok = t.data.values(ref.row, col);
        if !ok {
            format(r.error, "Invalid ", t.name, " field ", col.name, " at row ", ref.row, ".");
            return false from capture_source;
        }
        var used = false;
        for i in cells.count { if !cells.missing(i) { used = true; break; } }
        if !used { continue; }
        let target .= r.source_table(relation.target);
        let link .= a.links.push(ArchiveLink { col.name, col.many, target, cells });
        for i in cells.count {
            if !cells.missing(i) && !link.valid_link(i) {
                a.diagnostics.push(ArchiveDiagnostic.Unresolved { ref, col.name });
                break;
            }
        }
    }
    let links = a.links[first..];
    sort(links) { x, y => compare(x.name, y.name) < 0 };
    t.captured[ref.row] = a.rows.len as i32;
    return a.rows.push(ArchiveRecord { ref, links });
}

fn capture_source(r: ArchiveReader, row: i64) -> bool {
    let err .= r.error;
    let base .= r.source_table("BaseItemTypes");
    let item .= r.capture(ArchiveRef { base, row });
    let skills .= r.source_table("SkillGems");
    let owner = skills.data.column("BaseItemType");
    if owner.kind != game::Kind.Ref || owner.many {
        err.append("Expected a readable SkillGems table."); return false;
    }
    var found = false;
    for i in skills.data.count {
        let key = skills.data.cells(i, owner);
        if key.missing(0) || key.integer(0) != row { continue; }
        found = true;
        let skill .= r.capture(ArchiveRef { skills, i });
        r.capture_skill(skill);
    }
    var uncut = false;
    item.each_related("ItemClass") { kind => uncut = uncut_gem_class(gem_text(kind.table.data, kind.row, "Id")); };
    if !found && !uncut { format(err, "No SkillGems row for ", gem_text(base.data, row, "Id")); return false; }
    return true;
}
