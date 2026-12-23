#!/usr/bin/env bash
set -euo pipefail
runner=$PWD/goose-test
mkdir -p .cache/goose
project=$(mktemp -d .cache/goose/project-XXXXXXXX)
trap 'rm -rf "$project"' EXIT
mkdir -p "$project/tests/fixtures"
(
cd "$project"
printf original >tests/fixtures/input
cat >tests/basic.goose <<'GOOSE'
import testing;
import process;
fn test_numbers(t: Test&) {
    t.each([1, 2, 3]) { n => t.equal(n + n, n * 2); };
    t.each(["zero", "one"]) { text => t.nonempty(text); };
}
fn test_files(t: Test&) {
    let path = t.fixture("a/b.txt", "data");
    t.file_equal(path, "data");
    t.dir_exists(t.temp_dir("out/nested"));
    t.equal(t.read_fixture("fixtures/input"), "original");
}
fn test_cli(t: Test&) {
    let out, _ = t.expect([t.binary("echo"), "ok"]);
    t.equal(out, "ok\n");
}
GOOSE
export GOOSE_TEST_BINARY_echo=/bin/echo
"$runner" verify tests/basic.goose --strict >log
grep -q '7 passed, 0 failed' log
)
(
cd "$project"
cat >tests/bad.goose <<'GOOSE'
import testing;
fn test_wrong(t: Test&) {
    t.equal(17, 18);
}
GOOSE
if "$runner" run tests/bad.goose >log; then exit 1; fi
grep -Fq 't.equal(17, 18);' log
)
(
cd "$project"
cat >tests/plain.goose <<'GOOSE'
fn test_one() { assert(1 == 1); }
fn test_one_more() { assert(2 == 2); }
GOOSE
bin=$("$runner" build tests/plain.goose)
"$bin" --list --format json >manifest
grep -Fq '"version":1' manifest
grep -Fq '"name":"plain::test_one"' manifest
grep -Fq '"name":"plain::test_one_more"' manifest
"$bin" --exact plain::test_one >log
grep -q '1 passed, 0 failed' log
! grep -q one_more log
"$bin" >log
grep -q '2 passed, 0 failed' log
)
(
cd "$project"
rm tests/bad.goose
unset GOOSE_TEST_BINARY_echo
cat >goose-test.conf <<'CONF'
binary.echo=/bin/echo
profile.ci.backend=both
profile.ci.jobs=2
profile.ci.strict=true
group.basic=exclusive
CONF
printf '// fn test_not_real() {}\n' >tests/helper.goose
"$runner" --list >log
test "$(wc -l <log)" = 5
"$runner" --list --format json >manifest
grep -q 'plain::test_one_more' manifest
"$runner" --quiet >log
grep -q 'aggregate: 9 passed' log
"$runner" 'basic::test_numbers[2]' --profile ci >log
grep -q 'aggregate: 2 passed' log
"$runner" --debug test_cli >log
grep -q 'aggregate: 1 passed' log
)
(
cd "$project"
cat >tests/fault.goose <<'GOOSE'
import os;
fn test_exit() { exit(0); }
fn test_assert() { assert(false); }
fn test_spin() { while clock_ns() > 0 {} }
fn test_ok() { assert(true); }
GOOSE
rc=0
"$runner" fault --isolation process --jobs 2 --timeout 1 --json results --junit report >log || rc=$?
test "$rc" = 124
grep -q 'CRASH fault::test_exit' log
grep -q 'FAIL fault::test_assert: assert failed' log
grep -q 'TIMEOUT fault::test_spin' log
grep -q 'PASS fault::test_ok' log
grep -q 'aggregate: 1 passed, 3 failed' log
grep -q 'fault::test_exit' results
grep -q 'fault::test_spin' report
"$runner" --failed --list fault >log
test "$(wc -l <log)" = 3
rc=0
"$runner" --failed fault::test_exit --isolation process --retries 1 >log 2>&1 || rc=$?
test "$rc" = 1
grep -q 'Retry tests/fault.goose' log
grep -q 'CRASH fault::test_exit' log
"$runner" plain --isolation process --jobs 2 --quiet >log
grep -q 'aggregate: 2 passed' log
)
(
cd "$project"
# Both backends must replay the original selection, even if debug clears it.
printf '\nplain::test_one\n' >.cache/goose/history/tests/plain.goose.failed
"$runner" plain --both --failed >log
grep -q 'aggregate: 2 passed' log
if "$runner" plain --strict >log; then exit 1; fi
grep -q 'no assertions' log
"$runner" --help | grep -q -- '--isolation'
)
