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
