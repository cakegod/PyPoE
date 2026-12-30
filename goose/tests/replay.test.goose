// One row per CLI invocation, with deduplicated binary snapshots. No Python
// fixture loader, network, game installation or persistent state is needed.
import std;
import os;
import base64;
import testing;
import process;
import .replay_helpers;

fn replay(t: Test&) {
    let lines = split(embed_file("fixtures/replay/files.b64"), '\n');
    var data:    u8[>..]  = [];
    var offsets: i64[>..] = [];
    for line in lines {
        offsets.push(data.len);
        if !base64::decode(data, line) { t.check(false, "invalid replay data"); }
    }
    var repo: u8[>..] = [];
    if !env("PYPOE_TEST_REPO", repo) || repo.len == 0 { t.check(false, "PYPOE_TEST_REPO is not set; run tools/goose-test ..."); }
    var filter: u8[>..] = [];
    env("PYPOE_REPLAY", filter);
    let rows = embed_file("fixtures/replay/cases.tsv");
    var seen = 0;
    var index = 0;
    for row in split(rows, '\n') {
        if row.len == 0 { continue; }
        let fields = split(row, '\t');
        if fields.len != 7 { t.check(false, row); }
        let name = fields[0];
        let current = index;
        index++;
        if find(name, filter) < 0 && filter.len > 0 { continue; }
        seen++;
        t.it(case_label(name, current)) {
            {
                check_row(t, name, fields[..], current, data[..], offsets[..], repo[..]);
            }
        };
    }
    if seen == 0 { t.check(false, str("no replay cases match: ", filter)); }
    t.check(seen > 0);
}
