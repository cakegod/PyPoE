import gems from "../../gems";
import maintainer from "..";
import profiling from "../../profiling";
import source from "../../source";
import game from "../../game";
import storage from "../../storage";
import formats from "../../formats";
import testing;
import std;

fn observed<T>(t: T&, f: profiling::Facts&, evidence: u8[:], title: u8[:], revision: i64) {
    let facts = split(trim(f.rows), '\n');
    let rows = split(trim(evidence), '\n');
    t.equal(rows.len, facts.len);
    for row, i in rows {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        t.equal(fields.len, 7);
        t.equal(str(fields[0], "\t", fields[1], "\t", fields[2]), facts[i]);
        t.equal(fields[3], title); t.equal(fields[4], str(revision));
        let line, ok = parse_int(fields[5]);
        t.check(ok && line > 0);
        t.check(fields[6] == "direct" || fields[6] == "candidate" || fields[6] == "unresolved");
        t.equal(starts_with(fields[2], "="), fields[6] == "unresolved");
    }
}
