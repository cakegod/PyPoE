#!/usr/bin/env bash
set -eu
mkdir -p .cache/goose
out=$(mktemp -d .cache/goose/regression.XXXXXXXX)
trap 'rm -rf "$out"' EXIT
./goose-test list examples/basic.goose >"$out/list" & first=$!
./goose-test list tests/negative.goose >"$out/other"
wait "$first"
grep -q test_skip "$out/other"
test "$(wc -l <"$out/list")" = 2
for backend in serial parallel; do
    hash=$(printf '%s' "examples/basic.goose/$backend" | sha256sum)
    rm -rf ".cache/goose/gt-${hash%% *}/wrap"
done
./goose-test verify examples/basic.goose --jobs 2 >"$out/basic"
for backend in serial parallel; do
    hash=$(printf '%s' "examples/basic.goose/$backend" | sha256sum)
    test ! -e ".cache/goose/gt-${hash%% *}/wrap"
done
test "$(grep -c '11 passed, 0 failed, 0 skipped; 1010 iterations' "$out/basic")" = 2
./goose-test verify tests/collision.goose --jobs 2 >"$out/collision"
test "$(grep -c '1 passed, 0 failed, 0 skipped; 0 iterations' "$out/collision")" = 2
./goose-test run examples/basic.goose --debug --seed 76 --case 0 --filter bits | grep '1 iterations'
if ./goose-test run examples/basic.goose --debug --filter nonexistent >"$out/empty" 2>&1; then exit 1; fi
for jobs in 1 2; do
    code=0
    ./goose-test run tests/negative.goose --jobs "$jobs" >"$out/negative$jobs" || code=$?
    test "$code" = 1
    grep -q '^teardown$' "$out/negative$jobs"
    grep -q 'expected 5, got 4' "$out/negative$jobs"
    grep -q '2 passed, 3 failed, 1 skipped' "$out/negative$jobs"
done
cmp "$out/negative1" "$out/negative2"
./goose-test verify examples/commands.goose --jobs 2
if ./goose-test run tests/negative.goose --failed --json "$out/report" --junit "$out/suite" >"$out/failed"; then exit 1; fi
grep -q '0 passed, 3 failed' "$out/failed"
test "$(wc -l <"$out/report")" = 4
grep -q 'failures="3"' "$out/suite"
code=0
./goose-test run tests/negative.goose --filter test_skip --debug --junit "$out/skip" || code=$?
test "$code" = 4
grep -q 'by design &amp; &lt;optional&gt;' "$out/skip"
./goose-test run tests/negative.goose --filter test_skip --debug --allow-skipped --junit "$out/skip-allowed" --quiet
for mode in debug native; do
    if ./goose-test run tests/shrink.goose --seed 41 --case 0 --"$mode" >"$out/shrink-$mode"; then exit 1; fi
    grep -q 'shrunk to 17' "$out/shrink-$mode"
done
cmp "$out/shrink-debug" "$out/shrink-native"
if GT_REPRODUCE=1 ./goose-test run tests/retry.goose --debug >"$out/before"; then exit 1; fi
grep -qx 'retry::test_retry' .cache/goose/history/tests/retry.goose.failed
./goose-test verify tests/retry.goose --failed >"$out/after"
test "$(grep -c '^\[debug\] PASS|^\[native\] PASS\|^PASS' "$out/after")" = 0
! grep -q 'test_other' "$out/after"
if ./goose-test run tests/commands_negative.goose --jobs 3 >"$out/commands"; then exit 1; fi
grep -q 'expected a relative fixture path' "$out/commands"
grep -q 'output exceeded 1024 bytes' "$out/commands"
grep -q 'timed out after 30 ms' "$out/commands"
grep -q 'cannot write fixture: parent/escape' "$out/commands"
grep -q 'unexpected file: extra' "$out/commands"
./goose-test --version | grep -q 'v2026.6'
for cmd in run list check verify verify-many; do
    ./goose-test "$cmd" --help >"$out/help"
    grep -q "Usage: goose-test $cmd" "$out/help"
done
for args in 'verify examples/basic.goose --native' 'check examples/basic.goose --json x' 'run examples/basic.goose --debug --native' 'list examples/basic.goose --case 1' 'run examples/basic.goose --quiet --verbose'; do
    status=0; ./goose-test $args || status=$?
    test "$status" = 2
done
GOOSE_TEST_CACHE_INPUT=$(basename "$out") ./goose-test list tests/collision.goose >"$out/wrapped"
hash=$(printf %s tests/collision.goose/parallel | sha256sum)
test -L ".cache/goose/gt-${hash%% *}/wrap/.cache/goose/${out##*/}"
