import std;
import os;
import process;
import testing;

fn pinned_monster_filter_lookahead_and_existing_regex_contract(t: Test&) {
    var root: u8[>..] = [];
    if !env("PYPOE_TEST_POE2_CLIENT", root) || root.len == 0 { t.omit(Omit.Skip, "set PYPOE_TEST_POE2_CLIENT to the pinned 1.0.1.2.2 client"); return; }
    var repo: u8[>..] = [];
    t.check(env("PYPOE_TEST_REPO", repo));
    let exe = str(repo, "/.cache/goose/pypoe");
    let work = t.temp_dir("", Scratch.Fresh);
    let home = str("HOME=", work);
    let profile = str("USERPROFILE=", work);
    let appdata = str("APPDATA=", work);
    let environment: const u8[:][] = ["LANG=C.UTF-8", home[..], profile[..], appdata[..]];
    fn invoke(option: u8[:], value: u8[:], code: i64) -> u8[>..], u8[>..] {
        let argv: const u8[:][] = [exe[..], "monster", "export", "--game", "2", "--data-dir", root[..], "--patch", "1.0.1.2.2", "--quiet", option, value];
        let _, expect_out, expect_err = t.command(argv, ProcessOptions { cwd: work, environment: environment, limit: 32768, timeout_ms: 30000 }, Exit.Code { code }); return expect_out, expect_err;
    }
    let expected, stderr = invoke("--id", "Any", 0);
    t.check(expected.len > 0);
    t.equal(stderr.len, 0);
    for pattern in ["^Any$", "Any$", "(?=Any)Any$", "^(?!Other)(?:Any|AnotherNeverPresent)$"] {
        let body, err = invoke("--filter-id", pattern, 0);
        t.equal(body[..], expected[..], pattern);
        t.equal(err.len, 0, pattern);
    }
    for invalid in ["(", "(?=Any", "(?=Any)(*ACCEPT)", "(?=Any)Any\\K"] {
        let body, err = invoke("--filter-id", invalid, 2);
        t.equal(body.len, 0, invalid);
        t.check(find(err, "argument --filter-id: invalid regular expression") >= 0, invalid);
    }
}
