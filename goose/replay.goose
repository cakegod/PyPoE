import std;
import os;
import game from "./game";
import source from "./source";

// Both endpoints use the normal exporter. Only the current build receives
// old numeric inputs, never pointers, list offsets, IDs or foreign ordinals.
fn replay_draft(a: u8[:][:]) {
    let passive = a[1] == "replay-passive";
    if a.len < 9 || a.len > 12 || (a[2] != "1" && a[2] != "2") || a[7].len == 0 || !source::valid_patch(a[3]) || !source::valid_patch(a[5]) || !game::at_least(a[5], a[3]) || game::at_least(a[3], a[5]) || !is_dir(a[4]) || !is_dir(a[6]) || a[4] == a[6] {
        fail(str(a[1], " GAME OLD_PATCH OLD_ROOT NEW_PATCH NEW_ROOT ID FIELD [up to four fields]"));
    }
    let id = if a[2] == "1" { 1 } else { 2 };
    if passive && id != 2 { fail("Passive replay supports PoE 2 only"); }
    var changes:  game::Substitution[>..] = [];
    var stat_ids: const u8[:][>..]        = []; var storage_bytes: u8[>..] = [];
    fn inputs(root: u8[:], build: u8[:], prior: bool) -> i64 {
        let client = source::client_build(root, build); if client.failed { fail(client.text); }
        var data: u8[>..] = []; var fields: game::Column[>..] = []; var tables: game::Table[>..] = [];
        wiki_tables(root, build, "English", id, [if passive { "PassiveSkills" } else { "Mods" }, "Stats"], 2, data, fields, tables);
        let subject = tables[0]; let stats = tables[1]; var names = game::RowIndex {};
        if !names.build(subject, subject.column("Id")) { fail("Ambiguous source identities"); }
        let row = names.lookup(a[7]); if row < 0 { fail("Entity missing from build"); }
        for name, i in a[8..] {
            let slot = game::roll_slot(name, passive); let field = subject.column(name);
            if slot < 0 || field.encoding != "int" { fail("Expected a supported numeric field for this draft"); }
            for previous in a[8..8 + i] { if previous == name { fail("Duplicate field"); } }
            let value = subject.cells(row, field); if value.missing(0) { fail("Missing roll"); }
            var key = str("");
            if slot > 0 {
                var target = -1;
                if passive {
                    let refs, valid = subject.list(row, subject.column("Stats"));
                    if !valid || refs.missing(slot - 1) { fail("Missing passive stat slot"); }
                    target = refs.integer(slot - 1);
                } else {
                    let c = subject.column(str(if id == 1 { "StatsKey" } else { "Stat" }, slot));
                    let ref = subject.cells(row, c); if ref.missing(0) { fail("Missing modifier stat slot"); }
                    target = ref.integer(0);
                }
                if target < 0 || target >= stats.count { fail("Invalid stat slot"); }
                let label, ok = stats.text(target, stats.column("Id")); if !ok || label.len == 0 { fail("Invalid stat identity"); }
                key.append(label);
            }
            if prior { let at = storage_bytes.len; storage_bytes.append(key); stat_ids.push(storage_bytes[at..]); changes.push(game::Substitution { name, 0, value.integer(0) }); }
            else {
                if stat_ids[i][..] != key[..] { fail("Stat slot changed identity"); }
                changes[i].current = value.integer(0);
            }
        }
        return row;
    }
    let left = inputs(a[4], a[3], true); let right = inputs(a[6], a[5], false);
    fn render(root: u8[:], build: u8[:], row: i64, restore: game::Substitution[:], drafts: Drafts&) {
        var none: const u8[:][>..] = [];
        var request = WikiRequest { if passive { "passive" } else { "mod" }, id, none[..], none[..], none[..], none[..], "", false };
        var selection = RowOptions {};
        if passive {
            selection.start = row; selection.stop = row + 1;
            passive_export(root, build, "English", request, selection, false, drafts, false, null, null, restore);
        } else { mod_export(root, build, "English", request, selection, false, drafts, false, null, [row], restore); }
        if drafts.pages.len != 1 { fail("Expected one draft"); }
    }
    var old = Drafts { [], [] }; var now = Drafts { [], [] };
    render(a[4], a[3], left, [], old); render(a[6], a[5], right, [], now);
    fn same(x: Page, y: Page) -> bool { x.label == y.label && x.body == y.body && x.hold == y.hold && x.out == y.out }
    print(if passive { "passive\t" } else { "modifier\t" }, id, "\t", a[3], "\t", left, "\t", a[5], "\t", right, "\t", review_text(a[7]));
    for change, i in changes { print("input\t", i, "\t", change.field, "\t", change.old, "\t", change.current, "\t", review_text(stat_ids[i])); }
    var minimal: i64[>..] = [];
    for mask in 0..(1 << changes.len) {
        var current = Drafts { [], [] }; var restore: game::Substitution[>..] = [];
        for change, i in changes { if (mask & (1 << i)) != 0 { restore.push(change); } }
        if mask != 0 { render(a[6], a[5], right, restore, current); }
        let page = if mask == 0 { now.pages[0] } else { current.pages[0] };
        let matches = same(page, old.pages[0]);
        print("trial\t", mask, "\t", matches, "\t", same(page, now.pages[0]), "\t", review_text(page.body), "\t", review_text(page.hold));
        if matches {
            var necessary = true; for subset in minimal { if (mask & subset) == subset { necessary = false; } }
            if necessary { minimal.push(mask); }
        }
    }
    for mask in minimal { print("minimal\t", mask); }
    print("end\t", minimal.len);
}
