#!/usr/bin/env bash
set -euo pipefail
# Native baseline/candidate evaluation is separate; this verifies every
# maintainer test program with the ordinary isolated debug/native runner.
mkdir -p .cache/goose/maintainer-gate
out=$(mktemp -d .cache/goose/maintainer-gate/run.XXXXXX)
shopt -s nullglob
suites=(goose/maintainer/tests/*.test.goose)
(( ${#suites[@]} )) || { echo 'No maintainer suites found' >&2; exit 1; }
tools/goose-test verify-many "${suites[@]}" --jobs "${GOOSE_TEST_JOBS:-1}" --suite-jobs 1 \
  --json "$out/tests.jsonl" --junit "$out/tests.xml"
printf 'Native/debug maintainer gate: %s\n' "$out"
